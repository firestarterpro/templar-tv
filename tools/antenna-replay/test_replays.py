"""Made-up pictures: no real recording."""
import random, unittest
import commercials as c, replays as r


class Wipes(unittest.TestCase):
    def test_learns_the_wipes_and_pairs_them(self):
        rng = random.Random(4)
        scene = lambda: bytes(rng.randrange(256) for _ in range(r.SIZE))
        lead_in, lead_out = scene(), scene()
        pictures, want, at = [], [], 0
        for k in range(8):
            for wipe, still in ((lead_in, 60), (lead_out, 400)):    # a replay of 6 seconds, then 40 of play
                shot = scene()
                pictures += [wipe] + [shot] * still
            want.append((k * 46.2 + 0, k * 46.2 + 6.1))
        opening = [scene()] * 100
        found = r.pair(r.wipes(r.passing(b''.join(opening + pictures))))
        self.assertEqual(len(found), 8)
        for (a, b), (x, y) in zip(found, want):
            self.assertAlmostEqual(a, x + 10, delta=0.3)
            self.assertAlmostEqual(b, y + 10, delta=0.3)

    def test_nothing_that_comes_back(self):
        rng = random.Random(5)
        data = b''.join(bytes(rng.randrange(256) for _ in range(r.SIZE)) for _ in range(300))
        self.assertEqual(r.pair(r.wipes(r.passing(data))), [])


class Logo(unittest.TestCase):
    def picture(self, rng, logo):
        """Edges of one second: scattered points, and the logo in the top left corner."""
        out = []
        for k in range(4):
            bits = rng.getrandbits(c.BITS) & rng.getrandbits(c.BITS) & rng.getrandbits(c.BITS)
            if logo:
                for row in range(10, 26, 2):
                    bits |= 0b1111 << (c.GW * (c.GH - 1 - row) + c.GW - 24 - k)
            out.append(bits)
        return tuple(out)

    def test_learns_the_logo_shown_while_the_score_is_away(self):
        rng, edges, shown, want = random.Random(6), [], [], []
        for k in range(12):
            for away, logo, length in ((False, False, 30), (True, k % 3 != 2, 8)):      # every third time: a stats card
                if logo:
                    want.append((len(edges), len(edges) + length))
                edges += [self.picture(rng, logo) for _ in range(length)]
                shown += [0.1 if away else 0.9] * length
        self.assertEqual(r.by_logo(edges, shown), want)
        a, b = want[0]
        self.assertEqual(r.by_logo(edges, shown, [(a - 5, b + 5)]), want[1:])

    def test_no_logo(self):
        rng = random.Random(7)
        edges = [self.picture(rng, False) for _ in range(300)]
        self.assertEqual(r.by_logo(edges, [0.1 if t % 30 < 8 else 0.9 for t in range(300)]), [])


if __name__ == '__main__':
    unittest.main()
