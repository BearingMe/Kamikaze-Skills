# Get the assets

Use this when the draft is approved. It turns the cards of the draft into real pictures and sounds. The columns of `shots.md` and `assets.md` are in [SKILL.md](../SKILL.md#leaves), and paths of scripts are relative to the skill's folder.

**1. Get them.** The files go in `assets/`, named by id, the originals in `assets/raw/`, and the scripts that made or changed them in `make/`.

| How | Do |
|---|---|
| `have` | ask for all of them in one message, and say how to send them: the original file, not a copy from a chat. Open each file. A song must have the length that the script counts on |
| `find` | search with the fetch skills, first where the thing itself comes from: the maker, the event, the author. Look at a sheet of frames before you keep a clip. Write its page, author and rights the moment you save it |
| `make` | one finished example of each kind, and of the hardest one, in the final look. The rest belongs to production, unless the same script makes it for little more |
| `film` | follow [shooting-list.md](shooting-list.md): a list for the person with the camera, with a test scene first. A voice that the user still has to record is in it too. A web page or a post you capture yourself: close its banners, keep its name and date in the picture, and crop what must not be read. Never rewrite it |

- **Is it real?** Pages give wrong names, places and years, and some clips are made by AI. Check who, where and when in a second source. A number, a name or a quote inside a picture is checked like the script.
- Words you invent for a picture, such as a message on a phone, belong to the script: show them to the user.
- A preview with a watermark is a `stand-in`, not an asset. So is a picture of something similar.
- Found, but still to be cut out or framed? `raw`. Less than two thirds of the film's size? `weak`, with its size: once it is inside a bigger file, nobody sees why it is soft.
- No skill for sounds? Look on Freesound and Wikimedia Commons. The original of a Freesound file needs an account: its preview is `weak`, and good enough to choose.
- A share-alike licence also covers what is made from the picture: tell the user.
- Anything paid, or that needs an account or somebody's permission: ask first.
- Can't find it? Leave the card, write `missing`, and offer another picture for those words.

**2. Put them in the draft.** Fill in `File` and run `scripts/draft.py` again. `still_missing` lists the cards and the stand-ins that are left. Sounds go in the row of the shot where they start, as `a02 + m01 sound`. The draft shows letters and captions in plain type, so also make a sample of about ten seconds of the hardest part in the final look, with the letters that the film has.

**3. Check** with a fresh agent, if you can start one. Give it `eval/check-assets.md` and the paths of the sheets, `assets.md`, the script, the spec, the decisions and the shooting list if there is one. Nothing about how you chose. Fix what is serious, and check again only what you changed. Where it disagrees with something the user chose, the user's choice stays, and you tell them. If you cannot start one, answer the same points yourself and say that the check was not independent.

**Stop,** also if the user wants no questions: the next stage is not yours to start. Give the paths of the draft, the sheets and the sample. List what is missing, weak or without clear rights, what you changed after the check, and what the user has to film or send. Production of a part starts when all its assets are approved, or the user says to go without one. You can't hear or see it move: ask them to.
