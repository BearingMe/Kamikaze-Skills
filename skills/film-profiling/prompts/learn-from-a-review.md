# Learn from a review

The user watched a film that was made with the profile. The result is a better profile, not only a better film.

1. **Write down their words,** and sort them: what they praise, what they reject, what they ask for. What they don't mention is not approved. Unless they approved the film as a whole: then everything but their complaints is `approved with the film`.
2. **Lock what they praise.** `approved`, with the date. Its values stay as they are, even if you see something better.
3. **Find the cause of each complaint** before you change a rule. There can be two.
   - **Look first at the place they mean:** the sheet of that minute, beside the same minute of an approved film. An average hides it. Nine shots with a normal length are one long shot if they all look alike.
   - Then compare the settings of both films, such as the level of the music, and then the numbers:

   ```bash
   uv run scripts/pictures.py shots new.mp4 --out sheets --start 50 --end 130
   uv run scripts/pictures.py measure old.mp4 new.mp4 --against <profile>/targets.json
   uv run scripts/voice_delivery.py approved.wav new.wav --sentences
   ```

   For a voice, [references/voice-numbers.md](../references/voice-numbers.md) goes from what they say to the number and the remedy.

   | The cause | Then |
   |---|---|
   | the film did not follow the profile | the profile stays. Ask why nobody saw it: a check that says so belongs to the rule |
   | the profile says it, and it is wrong | replace the rule. Mark it `on trial` |
   | the profile says nothing, or only a guess | add the rule with its value, `on trial` |
   | it was right for them and not for this story | it belongs to the film's `decisions.md` |
   | you find none | ask one question. No questions wanted: write it under `Open` in the guide |

4. **Take in what was new and loved.** The film did something that the profile doesn't say, and they want it again: a new rule, marked `user`. Does its value change with each film, such as one colour for each? Write what stays, what changes, and which values are taken. If they only praise it, it stays with that film, noted in `sources.md`.
5. **Change only that.** One rule replaces another: search for the old value in every file, scripts and `example/` too. Write the rule and its value, not the story of how it came. Say no more than they said: "too many effects here" is not "no effects". "A little" is one small step, such as 3 dB. What they ordered for this film beats a `chosen` or a `guess` that says otherwise.
6. **A number that changed** goes into `targets.json` too: save it again, from all the films that count for it. Pictures and voice are saved apart. Their taste wins over the channel's number: say it in the row.
7. **Run `form.py check`,** and tell the user what changed, in a few lines: the rule before, the rule now. This takes the place of the summary at the skill's stop.
8. **See it proved.** Correct the film and show it again, and keep the version they saw. If they don't want this film changed, the rule waits for the next one: name it when you show that one. Their yes turns `on trial` into `approved`.

**When is a profile proved?** When they approve a film on a new theme as it is. With a complaint open, it stays a draft, even if they love the film. Then write `proved by <film>, <date>` as status in the guide and in `decisions.md`, and save the scripts, the clips and the voice of that film that the next one can use.
