import json, unittest
from unittest import mock
import replay


def probe(*tracks):
    streams=[dict(id=hex(pid),codec_type='audio',tags=dict(language=lang) if lang else {}) for pid,lang in tracks]
    return mock.patch('replay.sp.run',return_value=mock.Mock(stdout=json.dumps(dict(streams=streams)).encode()))


class MainAudioFirst(unittest.TestCase):
    def test_unlabeled_tracks_go_by_number(self):
        with probe((0x85,''),(0x84,'')):
            self.assertEqual(replay.main_audio_first(b''),['-map','0:i:132?','-map','0:i:133?','-metadata:s:a:0','language=eng'])

    def test_label_beats_number(self):
        with probe((0x34,'spa'),(0x35,'eng')):
            self.assertEqual(replay.main_audio_first(b''),['-map','0:i:53?','-map','0:i:52?'])

    def test_one_track_is_not_labeled(self):
        with probe((0x31,'')):self.assertEqual(replay.main_audio_first(b''),['-map','0:i:49?'])

    def test_unreadable_keeps_everything(self):
        with mock.patch('replay.sp.run',return_value=mock.Mock(stdout=b'')):self.assertEqual(replay.main_audio_first(b''),['-map','0:a?'])


if __name__=='__main__':unittest.main()