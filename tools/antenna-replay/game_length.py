"""The one setting for how long a game is recorded, shared by the scheduler and overtime.py."""
import os

# Minutes from the start of the recording job (not from tip-off) to its first planned end.
GAME_MINUTES = int(os.getenv('ANTENNA_GAME_MIN', '210'))
