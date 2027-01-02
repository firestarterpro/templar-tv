"""Synthetic caption data only."""
import unittest
import captions as c


class Captions(unittest.TestCase):
    def roll(self, words, at):
        """Roll-up captions: mode, carriage return, then the letters in pairs."""
        text = words + ' ' * (len(words) % 2)
        return [(at, (0x14, 0x25)), (at, (0x14, 0x2D))] + [(at + k / 30, (ord(text[k]), ord(text[k + 1]))) for k in range(0, len(text), 2)]

    def test_lines_and_their_times(self):
        lines = c.text_lines(self.roll('OWLS LEAD', 10) + self.roll('BY TWO', 14) + self.roll('NOW', 20))
        self.assertEqual([t for _, t in lines], ['OWLS LEAD', 'BY TWO', 'NOW'])
        self.assertEqual([round(at) for at, _ in lines], [10, 14, 20])

    def test_clock(self):
        self.assertEqual(c.clock(3725), '1:02:05')


if __name__ == '__main__':
    unittest.main()
