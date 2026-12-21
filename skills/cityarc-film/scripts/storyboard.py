"""The storyboard is data, never Python code. Coordinates refer to the cropped raster."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))

def write(path, data):
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf8")

EFFECTS = read(ROOT / "templates/effects.json")
TIMING = read(ROOT / "templates/timeline.json")
FPS, N, CUTS = (TIMING[key] for key in ("fps", "frames", "cuts"))
MACRO = {name for name, num in EFFECTS.items() if num in
         (3,4,7,8,9,10,11,12,14,17,18,19,20,22,23,24,25,26,27,28,29,36)}

def scaffold(folder, place, english):
    folder = Path(folder)
    file = folder / "storyboard.json"
    if file.exists():
        raise FileExistsError(file)
    (folder / "plates").mkdir(parents=True, exist_ok=True)
    names = ("lake rain cast terraces steam blueprint lights petals mineral pollen dew pour honey "
             "lotus gem eaves bridge stitch milk cap surf caustics blossom pastry spice basket "
             "noodles silk feathers lacquer moon ridge shoot peak mist flight glint skyline lake").split()
    shots = []
    for i, effect in enumerate(names):
        j = 0 if i == 38 else 5 if i == 6 else i
        s = dict(cn="", en="", effect=effect, file=f"plates/{j:02}.png", ink="light")
        if j == 0:
            s.update(cn=place, en=english)
        if i == 37:
            s.update(cn="这里是", en="THIS IS")
        if effect in MACRO:
            s["arc"] = [.4, .24]
        shots.append(s)
    write(file,dict(place=place,english=english,sources=[],shots=shots))
    return file

def prompts(board):
    out = {}
    for i, s in enumerate(board["shots"]):
        mode = s["effect"]
        if mode == "caustics" or s["file"] in out:
            continue
        if mode in MACRO:
            framing = ("Macro study, dark out-of-focus upper third. Show only the top arc of the "
                       "subject like a planet, extending past both sides. Apex at center 40% down, "
                       "left and right edges 64% down. Tangible texture, precise rim light.")
        else:
            framing = ("Wide establishing view, gently curving silhouette in lower half. "
                       "Low contrast upper third reserved for centered titles.")
        special = {
            "lake":"Clear water below 65%, small central landmark, no birds.",
            "cast":"Giant sun above distant mountains. Empty water below 88%, no boats or people.",
            "blueprint":"Actual illuminated night street, axial vanishing point, dark sky. Wet stone.",
            "pour":"Tea in a wide bowl. No pouring stream, expose liquid at x=67%, y=76%.",
            "honey":"Domed dessert, clear surface at x=68%, y=56%, no stream.",
            "skyline":"Elevated blue hour panorama. Warm windows over a river in bottom third.",
            "flight":"Leave the sky at mid-height clear of birds.",
        }.get(mode,"")
        out[s["file"]] = " ".join(["Use case: ads-marketing. Cinematic landscape still, 16:9.",
            str(board["place"]),s["cn"],s["en"],s.get("visual",""),framing,special,
            "Restrained colors, realistic local detail. No type, borders, watermarks or captions."])
    return out

def plate(root,s):
    p = (root / s["file"]).resolve()
    if not p.is_relative_to(root.resolve()):
        raise ValueError("Plate must be inside the storyboard folder")
    return p

def check(board, root, files=True):
    place = board["place"]
    if not place.strip() or len(place)>40 or any(x in place for x in '/\\:*?"<>|\0\r\n'):
        raise ValueError("Unsafe or empty place")
    shots = board["shots"]
    if len(shots) != len(CUTS)-1:
        raise ValueError("Expected 39 shots")
    if shots[0]["cn"] != place or shots[0]["en"] != board["english"] or shots[0]!=shots[-1]:
        raise ValueError("Match the opening and closing place, plate, label and motion")
    if not board.get("sources"):
        print("Review: add research sources to the storyboard before delivery")
    seen, missing = {}, []
    for j, s in enumerate(shots):
        mode = s["effect"]
        err = f"Shot {j+1}: "
        if mode not in EFFECTS or s.get("ink","light") not in ("light","dark"):
            raise ValueError(err+"unknown effect or ink")
        if not s["cn"].strip() or not s["en"].strip():
            raise ValueError(err+"supply both captions")
        if mode in MACRO:
            a,b = s["arc"]
            if not (.09<a<.78 and 0<=b<.81 and a+b<=1.05):
                raise ValueError(err+"measure arc in the cropped plate")
        elif "arc" in s:
            raise ValueError(err+"remove arc when changing to a wide effect")
        x,y,u,v=s.get("crop",[0,0,1,1])
        if not (0<=x<u<=1 and 0<=y<v<=1 and abs(s.get("dx",0))<=.22 and 0<=s.get("horizon",1)<=1):
            raise ValueError(err+"bad framing")
        key=(s["file"],x,y,u,v)
        if key in seen and j!=38 and mode!="caustics":
            a=shots[seen[key]]
            if not (a["effect"]=="blueprint" and mode in ("lights","skyline")):
                print(f"Review: shots {seen[key]+1} and {j+1} share a plate")
        seen[key]=j
        p=plate(root,s)
        if files and mode!="caustics" and not p.is_file():
            missing.append(str(p))
    if missing:
        raise FileNotFoundError("\n".join(missing))

def timing(i,n,cuts,shots):
    a,b = cuts[i:i+2]
    q=(n-a+.25)/(b-a)
    start,end=a,b
    if i in (0,len(shots)-1):
        # Treat the two bookends as one continuous take across the loop seam.
        start,end=cuts[-2],N+cuts[1]
        n+=N if i==0 else 0
    elif shots[i]["effect"]=="blueprint" and shots[i+1]["effect"]=="lights":
        end=cuts[i+2]
    elif shots[i]["effect"]=="lights" and shots[i-1]["effect"]=="blueprint":
        start=cuts[i-1]
    return q,(n-start+.25)/(end-start),(n-start+.25)/FPS
