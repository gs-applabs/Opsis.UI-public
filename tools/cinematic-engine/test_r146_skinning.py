import unittest
import numpy as np
from gltf_skinning import blend_skin


class SkinningTests(unittest.TestCase):
    def setUp(self):
        self.m = np.repeat(np.eye(4)[None], 8, axis=0)
        self.m[:, 0, 3] = np.arange(8)
        self.j = np.array([[0, 1, 2, 3]], dtype=np.uint16)
        self.k = np.array([[4, 5, 6, 7]], dtype=np.uint16)

    def test_four_weights(self):
        b = blend_skin(self.m, [self.j], [np.array([[.25]*4])])
        np.testing.assert_allclose(b[0, :3, 3], [1.5, 0, 0])

    def test_eight_weights(self):
        b = blend_skin(self.m, [self.j, self.k], [np.array([[.125]*4])]*2)
        np.testing.assert_allclose(b[0, :3, 3], [3.5, 0, 0])

    def test_normalize_across_sets(self):
        b = blend_skin(self.m, [self.j, self.k], [np.zeros((1, 4)), np.array([[0, 0, 0, .4]])])
        np.testing.assert_allclose(b, self.m[7:8])

    def test_invalid_weights(self):
        for w in ([0, 0, 0, 0], [-.1, 1, 0, 0], [float('nan'), 1, 0, 0], [1.1, 0, 0, 0]):
            with self.subTest(w=w), self.assertRaises(ValueError):
                blend_skin(self.m, [self.j], [np.array([w])])

    def test_invalid_indices(self):
        for j in (np.array([[0., 1., 2., 3.]]), np.array([[-1, 1, 2, 3]]), np.array([[8, 1, 2, 3]])):
            with self.subTest(j=j), self.assertRaises(ValueError):
                blend_skin(self.m, [j], [np.ones((1, 4))])

    def test_chunk_boundary(self):
        j = np.repeat(self.j, 8193, axis=0)
        w = np.full((8193, 4), .25)
        b = blend_skin(self.m, [j], [w])
        np.testing.assert_allclose(b[:, 0, 3], 1.5)

    def test_unpaired_sets(self):
        with self.assertRaises(ValueError):
            blend_skin(self.m, [self.j, self.k], [np.ones((1, 4))])

if __name__ == '__main__':
    unittest.main()
