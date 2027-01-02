"""Score-free Jellyfin game names derived from an explicit ordered matchup."""
from datetime import datetime
import re

def game_key(folder):
    stamp, title = folder.name[:19], folder.name[20:]
    start = datetime.strptime(stamp, '%Y-%m-%d %H-%M-%S')
    team = r"(?:[A-Za-z][A-Za-z.'-]*|76ers)(?: (?:[A-Za-z][A-Za-z.'-]*|76ers))*?"
    match = re.fullmatch(rf"Game ({team}) at ({team})(?: part ([1-9][0-9]*))?",title)
    if not match:
        raise ValueError("Use Game <Away> at <Home> in guide order. Add part N only when joining is unsafe.")
    away,home,part=match.groups()
    title=f"Game {away} at {home}"
    if part:title+=f" part {part}"
    return start.strftime('%Y-%m-%d-%H-%M-%S-')+re.sub('[^A-Za-z0-9]+','-',title).strip('-')
