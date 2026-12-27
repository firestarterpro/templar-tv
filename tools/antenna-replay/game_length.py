"""How long a game recording runs, shared by the scheduler and overtime.py. All in minutes."""
import os

# Start this long before tip-off, to catch the pregame show (an estimate: a 30 minute show and 5 spare).
PREGAME_MINUTES = int(os.getenv('ANTENNA_PREGAME_MIN', '35'))
# Kept after the game goes final, for the postgame show (an estimate).
POSTGAME_MINUTES = int(os.getenv('ANTENNA_POSTGAME_MIN', '45'))
# First planned end, counted from the start of the job. overtime.py moves it to fit the real game.
GAME_MINUTES = int(os.getenv('ANTENNA_GAME_MIN', '225'))
