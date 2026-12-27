"""python -m unittest test_commercials  (needs ffmpeg; makes its own synthetic clips)"""
import json, os, random, sqlite3, subprocess as sp, tempfile, unittest
from pathlib import Path
import commercials as c

BUG = 'drawbox=x=40:y=300:w=200:h=40:color=white:t=fill,drawbox=x=50:y=308:w=60:h=24:color=black:t=fill,' \
      'drawbox=x=130:y=308:w=60:h=24:color=black:t=fill'


def piece(path, source, seconds, tone, bug=False):
    """One scene that fades to a black, silent quarter second at both ends."""
    vf = (BUG + ',' if bug else '') + (f"drawbox=c=black:t=fill:enable='lt(t,0.15)+gt(t,{seconds - 0.15})'")
    sp.run(['ffmpeg', '-v', 'error', '-y', '-t', str(seconds), '-f', 'lavfi', '-i', f'{source}=s=640x360:r=30',
            '-f', 'lavfi', '-i', f'sine=frequency={tone}:duration={seconds}', '-vf', vf,
            '-af', f"volume=0:enable='lt(t,0.15)+gt(t,{seconds - 0.15})'", '-c:v', 'mpeg2video', '-q:v', '5',
            '-c:a', 'mp2', '-shortest', str(path)], check=True)


def join(dest, parts):
    listing = dest.with_suffix('.txt')
    listing.write_text(''.join(f"file '{p.as_posix()}'\n" for p in parts))
    sp.run(['ffmpeg', '-v', 'error', '-y', '-f', 'concat', '-safe', '0', '-i', str(listing), '-c', 'copy', str(dest)], check=True)


def at(*times):
    return [(t, 0) for t in times]


def scenes(*starts, end):
    """Hashes of a video whose picture changes to another scene at each (second, scene)."""
    out = []
    for (a, scene), (b, _) in zip(starts, starts[1:] + ((end, 0),)):
        out += [random.Random(scene).getrandbits(64)] * ((b - a) * c.FPS)
    return out


class Rules(unittest.TestCase):
    def test_boundary_needs_both(self):
        [(at, unsure)] = c.boundaries([(10, 10.2), (20, 20.2)], [(10, 10.3)])
        self.assertAlmostEqual(at, 10.1)
        self.assertAlmostEqual(unsure, 0.15)

    def test_a_cut_in_a_short_gap_between_words_is_no_boundary(self):
        self.assertEqual(c.boundaries([(10, 10)], [(9.98, 10.04)]), [])
        self.assertEqual(len(c.boundaries([(10, 10)], [(9.9, 10.1)])), 1)
        self.assertEqual(c.one_a_second([(5, 0.1), (5.8, 0.4), (9, 0.1)]), [(5.8, 0.4), (9, 0.1)])

    def test_chain_steps_over_a_stray_mark(self):
        self.assertEqual(c.spot_chains(at(0, 30, 37.3, 60, 75)), [[(0, 30), (30, 60), (60, 75)]])

    def test_often_counts_across_bitmaps(self):
        self.assertEqual(c.often([0b111, 0b011, 0b001, 0b001], 2), 0b011)
        self.assertEqual(c.often([0b111, 0b011, 0b001, 0b001], 4), 0b001)

    def test_gone_graphic_without_spots_is_listed_not_offered(self):
        shown = [0.9] * 100 + [0.0] * 60 + [0.9] * 100
        [br] = c.find_breaks(shown, [])
        self.assertEqual((br['start'], br['end'], br['confidence']), (101, 157, 0.4))
        self.assertEqual(c.find_breaks([0.9] * 300, at(0, 30, 60, 90)), [])

    def test_a_break_in_play_runs_from_the_first_spot_to_the_live_picture(self):
        # the last commercial ends at 175, then promos until the game is back at 218
        shown = [0.9] * 100 + [0.0] * 120 + [0.9] * 100
        hashes = scenes((0, 101), (115, 1), (145, 2), (175, 3), (218, 4), end=320)
        [br] = c.find_breaks(shown, at(115, 145, 175), hashes)
        self.assertEqual((br['start'], br['end'], br['confidence'], br['gone']), (115, 218 - c.LEAD_IN, 0.9, 100))

    def test_a_break_outside_play_ends_with_its_last_spot(self):
        shown = [0.9] * 100 + [0.0] * 600 + [0.9] * 100
        [br] = [b for b in c.find_breaks(shown, at(300, 330, 345, 375)) if b['confidence'] > 0.5]
        self.assertEqual((br['start'], br['end']), (300, 375))

    def test_a_show_goes_on_before_its_logo_is_back(self):
        shown = [0.9] * 100 + [0.0] * 170 + [0.9] * 100
        marks = at(101, 130, 160, 175, 205)                     # the first commercial is 29 seconds
        [show] = c.find_breaks(shown, marks, play=False)
        [game] = c.find_breaks(shown, marks)
        self.assertEqual((show['start'], show['end']), (101, 205))
        self.assertGreater(game['end'], 260)

    def test_a_commercial_that_airs_again_is_still_one(self):
        ad = [(t, 1000 + t) for t in range(0, 30, 3)]
        scene = [(at + t, n) for at in range(0, 800, 200) for t, n in ad + [(t, at * 10 + t) for t in range(30, 200, 5)]]
        self.assertFalse(c.program_check(scenes(*scene, end=800))(200, 230))

    def test_studio_talk_is_not_a_commercial(self):
        desk = [(t, t // 5 % 3) for t in range(0, 600, 5)]      # three cameras, over and over
        is_program = c.program_check(scenes(*desk, end=600))
        self.assertTrue(is_program(100, 130))
        self.assertFalse(c.program_check(scenes(*[(t, t) for t in range(0, 600, 5)], end=600))(100, 130))

    def test_without_a_graphic_nothing_is_trusted(self):
        self.assertEqual([b['confidence'] for b in c.find_breaks([None] * 100, at(0, 30, 60, 90))], [0.4])

    def test_a_labeled_timeout_moves_a_skip_past_the_stats_card(self):
        def moved(*labels):
            marks = [dict(start=100, end=240, confidence=0.9)]
            c.wait_for_play(marks, labels)
            return marks[0]['end']
        stop = dict(kind='timeout', start=80, end=276, confidence=0.8)
        self.assertEqual(moved(stop), 276 - c.LEAD_IN - c.LABEL_ERROR)
        self.assertEqual(moved(dict(stop, confidence=0.4)), 240)
        self.assertEqual(moved(stop, dict(kind='freethrows', start=250, end=280, confidence=0.8)), 240)

    def test_repeats_are_found_however_they_were_split(self):
        def ad(seed, n=120):
            return [random.Random(f'{seed}-{i // 4}').getrandbits(64) for i in range(n)]
        index = c.Index()
        index.add(1, ad('a'))
        index.add(2, ad('b'))
        self.assertEqual(index.find(ad('a')[20:] + ad('z', 30)), 1)
        self.assertEqual(index.find([v ^ 5 for v in ad('b')]), 2)
        self.assertIsNone(index.find(ad('new')[:100] + ad('a')[-20:]))


class Recording(unittest.TestCase):
    def test_marks_breaks_and_keeps_one_copy_of_each_ad(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            piece(tmp / 'game1.ts', 'testsrc', 40, 300, bug=True)
            piece(tmp / 'game2.ts', 'testsrc', 40, 300, bug=True)
            piece(tmp / 'adA.ts', 'mandelbrot', 30, 500)
            piece(tmp / 'adB.ts', 'testsrc2', 15, 700)
            folder = tmp / '2026-12-26 19-00-00 Game Alpha at Beta'
            folder.mkdir()
            video = folder / 'Replay.ts'
            join(video, [tmp / n for n in ('game1.ts', 'adA.ts', 'adB.ts', 'game2.ts', 'adA.ts', 'adB.ts', 'game1.ts')])
            (folder / 'status.json').write_text('{"start": "2026-12-26T19:00:00", "state": "Timer ended"}')
            (folder / 'channels.jsonl').write_text('{"at": "2026-12-26T19:00:00-06:00", "part": "Recording.ts", "channel": "29.1"}\n')
            first = c.process(video, tmp / 'lib')
            second = c.process(video, tmp / 'lib')
            sure = [(b['start'], b['end']) for b in first['breaks'] if b['confidence'] >= 0.5]
            self.assertEqual(len(sure), 2, first['breaks'])
            for (a, b), (x, y) in zip(sure, [(40, 85), (125, 170)]):
                self.assertLess(abs(a - x), 4)
                self.assertTrue(y - 8 < b < y + 1, (b, y))
            self.assertEqual((first['airings'], first['new_commercials']), (4, 2))
            self.assertEqual((second['airings'], second['new_commercials']), (4, 0))
            db = sqlite3.connect(tmp / 'lib' / 'commercials.db')
            self.assertEqual(db.execute('SELECT COUNT(*), COUNT(DISTINCT ad_id), MIN(channel) FROM airings').fetchone(),
                             (4, 2, '29.1'))
            db.close()
            self.assertEqual(len(list((tmp / 'lib' / 'clips').glob('*.mp4'))), 2)
            self.assertEqual(len(video.with_suffix('.edl').read_text().splitlines()), 2)
            self.assertEqual(len(json.loads((folder / 'marks' / 'commercials-1.json').read_text())['marks']), 2)
            self.assertEqual((folder / 'Replay.commercials.srt').read_text().count('-->'), 3)

            self.assertTrue(c.about(video)['game'])

            # while recording: a linked copy elsewhere gets the marks as they appear
            (tmp / 'Games').mkdir()
            os.link(video, tmp / 'Games' / 'linked.ts')
            (folder / 'status.json').write_text('{"start": "2026-12-26T19:00:00", "state": "Recording"}')
            c.follow(video, tmp / 'Games', every=0, patience=0)
            live = json.loads((folder / 'marks' / 'commercials-1.json').read_text())
            self.assertFalse(live['complete'])
            self.assertEqual(len(live['marks']), 2)
            for mark, (x, y) in zip(live['marks'], [(40, 85), (125, 170)]):
                self.assertLess(abs(mark['start'] - x), 4)
                self.assertTrue(y - 8 < mark['end'] < y + 1, mark)
            self.assertEqual((tmp / 'Games' / 'linked.commercials.srt').read_text().count('-->'), 3)


if __name__ == '__main__':
    unittest.main()
