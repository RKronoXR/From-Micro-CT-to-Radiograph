from itertools import product

import numpy as np
import pytest
import torch
from scipy.spatial import ConvexHull
from scipy.spatial.transform import Rotation

from acta_drr.geometry import Geometry, Pose, projection_matrix, rotations
from acta_drr.masks import project_mask
from acta_drr.projector import Projector, pixels, project_native, volume_tensor


@pytest.mark.parametrize("parallel", [False, True])
def test_native_point_projection_matches_independent_geometry(parallel):
    g = Geometry(voxel_mm=1, sod_mm=80, sdd_mm=100, parallel=parallel)
    p = Pose(-30, 17, 7, 42, 30, 2.8)
    shape = (21, 17, 13)
    point = np.array([4, 9, 3])
    rotated = Rotation.from_euler("yxz", [-30, 17, 7], degrees=True).apply(point - [10, 8, 6])
    position = rotated[:2] * 2.8 / (1 if parallel else (1 + rotated[2] / 80)) + [42, 30]
    homogeneous = projection_matrix(shape, p, g).numpy() @ [*point, 1]
    np.testing.assert_allclose(homogeneous[:2] / homogeneous[2], position, atol=1e-5)
    image = np.zeros(shape, np.float32)
    image[tuple(point)] = 1
    drr = project_native(image, (64, 86), p, g)
    y, x = np.indices(drr.shape)
    centroid = [(drr * x).sum() / drr.sum(), (drr * y).sum() / drr.sum()]
    np.testing.assert_allclose(centroid, position, atol=0.16)


@pytest.mark.parametrize("parallel", [False, True])
def test_mask_matches_projected_cube_silhouettes(parallel):
    g = Geometry(parallel=parallel)
    p = Pose(-37, 17, 5, 15.5, 15.3, 2.77)
    shape = (101, 251, 103)
    volume = np.zeros(shape, np.uint8)
    volume[50, 125, 51] = 1
    frame = (31, 32)
    actual = project_mask(volume, frame, p, g)
    # Independent reference from convex hulls of projected corners. This also covers
    # rays passing through less than one sampling step of a single lesion voxel.
    corners = np.array(list(product([-0.5, 0.5], repeat=3)))
    xyz = Rotation.from_euler("yxz", [-37, 17, 5], degrees=True).apply(corners)
    uv = xyz[:, :2] * 2.77 / (1 + g.divergence * xyz[:, 2:]) + [15.5, 15.3]
    hull = ConvexHull(uv).equations
    v, u = np.indices(frame)
    expected = ((np.stack([u, v], -1) @ hull[:, :2].T + hull[:, 2]) < 0).all(-1)
    np.testing.assert_array_equal(actual, expected)
    assert actual.sum() == 14


def test_parallel_constant_slab_and_empty_mask():
    ct = np.ones((9, 11, 7), np.float32)
    p = Pose(0, 0, 0, 10, 10, 1)
    geometry = Geometry(parallel=True)
    model = Projector(volume_tensor(ct, "cpu"), geometry)
    uv = pixels((0, 0, 21, 21), (21, 21), "cpu")
    image = model.render(p.tensor(), uv, 32)
    assert image[0, 10, 10].item() == pytest.approx(7 * 0.072, abs=1e-5)
    assert image[0, 0, 0].item() == 0
    assert not project_mask(np.zeros_like(ct), (21, 21), p, geometry).any()
    assert project_mask(ct, (21, 21), p, geometry).sum() == 99


def test_batch_and_gradients():
    vol = np.random.default_rng(42).random((10, 20, 12), dtype=np.float32)
    model = Projector(volume_tensor(vol, "cpu"), Geometry())
    pose = torch.tensor(
        [[10.0, 0.0, 3.0, 15.0, 12.0, 1.0], [-30.0, 5.0, 4.0, 11.0, 12.0, 1.5]], requires_grad=True
    )
    uv = pixels((3, 4, 23, 17), (14, 18), "cpu")
    images = model.render(pose, uv, 32)
    torch.testing.assert_close(images[1], model.render(pose[1:], uv, 32)[0])
    (grad,) = torch.autograd.grad(images.square().sum(), pose)
    assert torch.isfinite(grad).all() and (grad.abs().sum(0) > 0).all()
    torch.testing.assert_close(torch.linalg.det(rotations(pose)), torch.ones(2))


def test_invalid_geometry():
    with pytest.raises(ValueError):
        Geometry(sod_mm=500)
    with pytest.raises(ValueError):
        Pose(0, 0, 0, 1, 1, -1)
