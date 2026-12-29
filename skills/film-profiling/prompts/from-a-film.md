# From a finished film

The user likes a film and wants more like it. The result is a profile from its folder. The user's words decide what is a rule: read all that they said about the film before you read the files.

**The film's papers can contradict the film.** Decisions change on the way, and old lines stay. The finished film and the last answer win. Something is missing from the folder, such as the pictures or the music? Go on, and say so when you hand over.

1. **Divide every row of the film's `decisions.md`.** Could the next film, about something else, use the same answer? Then it goes into the profile's. The name of a song, a person or a place of this story does not. The kind of song does.
2. **Mark each one.** `approved` needs the user's words, with the date. A film that they approved as a whole, or asked to save as a profile, gives `approved with the film` to what one can see and hear in it. What you chose and nobody can see there stays `chosen`. What they rejected goes under **Never**, with the reason.
3. **Fill the form.** `form.py new` and `form.py check` show which decisions this film never had to answer.
4. **Write the guide** from the script, the shots and the finished film: `pictures.py shots` shows it as a viewer sees it. The story's chain gives **How a film goes**, without the names. Put the script, the shots and the sound in `example/`, and note at the top of each what the finished film does differently.
5. **Measure** the finished film with `pictures.py`, and the narrator alone with `voice_delivery.py`, both with `--save`. Cut other people's voices out first, with `--skip`: they change the numbers. A `times.json` from the film skills has the exact cuts, so take the lengths of the shots from it.
6. **Save what works, not a description of it.**
   - **Voice:** the clip with its exact words, engine, model, seed, options, the text **as it was given**, with tags and respellings, what was done to the sound afterwards, and one approved line to compare with. A transcript is not that text. Lines of one track can come from different sessions: find the recipe of each. Its licence gives a credit, and limits that hold for the whole line.
   - **Scripts:** a tool takes its paths as arguments and knows nothing of this film. It may call the script of a skill, whose folder it takes as an argument or finds by name. What only served this film goes to `example/`. Fonts and small files that a script needs lie beside it.
   - **`README.md`** in each folder: what each file does, its command, and what to change for each film.
7. **Prove it from its new place.** That a tool runs is not enough: make one piece of the finished film again and compare the two, frame by frame or number by number. Record one old line again with the recipe. If it is not the same as the approved one, something is missing from the recipe, or the computer is another one: then compare words, pitch and pace, and say so.

One film cannot say what is a rule and what was right only for this story. Put your doubts under **Open**, and look at them again after the second film.
