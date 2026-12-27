"""Invented teams, players and sentences: no broadcast text."""
import csv, json, tempfile, unittest
from pathlib import Path
from unittest import mock
import captions, segments, stat_claims as s

SUMMARY = dict(boxscore=dict(
    teams=[dict(team=dict(name='Owls', location='Ashton', abbreviation='ASH')), dict(team=dict(name='Foxes', location='Brook', abbreviation='BRK'))],
    players=[dict(statistics=[dict(athletes=[dict(athlete=dict(displayName=n)) for n in names])])
             for names in (['Sam Quillfeather', 'Max Ottery Jr.'], ['Max Vanterpool', "Al O'Dell"])]))
SAID = ['Quillfeather brings it up.', 'He has 30 or more points in five straight games.', 'Nice pass inside.', 'Good crowd here.', 'It is loud.',
        'Vanterpool checks in.', 'The Foxes are 4 for 25 from three.', 'Here comes the ball.', 'Lovely evening.', 'Save $20 this season on 3 tires.']


def lines(said=SAID, gap=20):
    return [(k * gap, text) for k, text in enumerate(said)]


class Claims(unittest.TestCase):
    def setUp(self):
        self.names = s.names_in(SUMMARY)

    def test_names(self):
        self.assertEqual(s.mentions('ottery and the ashton bench', self.names), ['Max Ottery Jr.', 'Owls'])
        self.assertNotIn('Max', self.names)         # two of them
        self.assertEqual(s.mentions("O'Dell to Sam", self.names), ["Al O'Dell", 'Sam Quillfeather'])

    def test_finds_claims_with_who_and_when(self):
        rows = s.collect(s.sentences(lines()), self.names)
        first = next(r for r in rows if 'straight' in r['claim'])
        self.assertEqual((first['at'], first['subject'], first['timeframe']), (20, 'Sam Quillfeather?', 'five straight games'))
        self.assertTrue(any(r['subject'] == 'Foxes' and '4 for 25' in r['claim'] for r in rows))

    def test_plain_play_is_no_claim(self):
        for text in ('Quillfeather drives and scores.', 'Three-point game with ten seconds left.', 'That is the second foul on Ottery.'):
            self.assertEqual(s.collect([(0, text)], self.names), [], text)

    def test_breaks_keep_only_talk_about_the_game(self):
        sents = s.sentences(lines())
        inside = s.collect(sents, self.names, [(0, 1000)])
        self.assertTrue(inside)
        self.assertFalse(any('tires' in r['claim'] for r in inside))

    def test_files_and_a_second_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / '2027-01-04 19-00-00 Game Owls at Foxes'
            folder.mkdir()
            video = folder / 'Replay.ts'
            video.write_bytes(b'')
            by_hand = Path(tmp) / 'hand.csv'
            by_hand.write_text('game,recording_time,subject,timeframe,claim,caption_words\n2027-01-04 Owls at Foxes,0:00:01,Owls,season,First,x\n', encoding='utf8')
            with mock.patch.object(captions, 'read', return_value=lines()), mock.patch.object(segments, 'find_event', return_value='1'), \
                    mock.patch.object(segments, 'get', return_value=SUMMARY), mock.patch('builtins.print'):
                s.main(['--import', str(by_hand), '--library', tmp])
                s.main([str(video), '--library', tmp])
                s.main([str(video), '--library', tmp])
            with open(Path(tmp) / 'claims' / 'claims.csv', encoding='utf-8-sig', newline='') as f:
                rows = list(csv.DictReader(f))
            own = json.loads((folder / 'claims' / 'claims-1.json').read_text(encoding='utf8'))['claims']
            self.assertEqual([r['how'] for r in rows].count('by hand'), 1)
            self.assertEqual(len(rows), len(own) + 1)
            self.assertEqual({r['game'] for r in rows}, {'2027-01-04 Owls at Foxes'})

    def test_no_names_when_espn_is_away(self):
        rows = s.collect(s.sentences(lines()), {})
        self.assertTrue(rows)
        self.assertEqual({r['subject'] for r in rows}, {''})


if __name__ == '__main__':
    unittest.main()
