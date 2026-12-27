import unittest

from main import ButtonMotion, DRAG_THRESHOLD, MARGIN, SIZE


class MotionTests(unittest.TestCase):
    def setUp(self):
        self.motion = ButtonMotion()
        self.motion.resize(800, 480)
        self.start = (800 - SIZE - MARGIN, MARGIN)
        self.motion.begin()

    def test_tap_with_jitter(self):
        self.motion.update(-3, 4)
        self.assertTrue(self.motion.end(0, 1))
        self.assertEqual(self.motion.position, self.start)

    def test_threshold_at_release(self):
        self.assertFalse(self.motion.end(-DRAG_THRESHOLD, 0))
        self.assertEqual(self.motion.position, (self.start[0] - DRAG_THRESHOLD, MARGIN))

    def test_offsets_are_relative_to_press(self):
        self.motion.update(-30, 40)
        self.motion.update(-70, 80)
        self.assertFalse(self.motion.end(-100, 120))
        self.assertEqual(self.motion.position, (self.start[0] - 100, MARGIN + 120))
        self.motion.begin()
        self.assertTrue(self.motion.end(0, 0))

    def test_drag_back_to_origin_is_not_a_tap(self):
        self.motion.update(-80, 60)
        self.assertFalse(self.motion.end(0, 0))
        self.assertEqual(self.motion.position, self.start)

    def test_all_corners_and_resize(self):
        for dx, x in [(-1000, 0), (1000, 800 - SIZE)]:
            for dy, y in [(-1000, 0), (1000, 480 - SIZE)]:
                self.motion.begin()
                self.assertFalse(self.motion.end(dx, dy))
                self.assertEqual(self.motion.position, (x, y))
        self.motion.resize(480, 320)
        self.assertEqual(self.motion.position, (480 - SIZE, 320 - SIZE))

    def test_cancel_does_not_tap_or_move_on_release(self):
        self.motion.cancel()
        self.assertFalse(self.motion.end(-90, 30))
        self.assertEqual(self.motion.position, self.start)
        self.motion.begin()
        self.assertTrue(self.motion.end(0, 0))

    def test_initial_resize_keeps_upper_right_alignment(self):
        motion = ButtonMotion()
        motion.resize(1, 1)
        motion.resize(800, 480)
        self.assertEqual(motion.position, self.start)
