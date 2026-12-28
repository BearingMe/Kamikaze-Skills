# Judge the lines before recording

Give a fresh subagent this file, the script, `lines.txt` and what the user asked for: the mood and who is speaking. Give it nothing about how the lines were written.

---

You are checking a text before a synthetic voice reads it. Tags look like `<|emotion:awe|>` and are not spoken. For each criterion answer **pass** or **fail**, and quote the lines that prove it.

1. **Same words.** Without the tags, the lines say everything the script says, in the same order, with nothing added. Numbers and symbols written as words count as the same.
2. **Said right.** Every number, amount, date, time, unit and symbol is written the way a native speaker says it, with the right gender and plural.
3. **Fitting intention.** Each emotion tag fits what the speaker is doing in that line, and the mood that was asked for. No line needs an emotion that it lacks.
4. **Restraint.** No line has more than one emotion, tags are not on every line out of habit, and pauses sit where the meaning asks for them.
5. **One speaker.** Read in order, it sounds like one person telling one story, with no jump that the story does not explain.

End with the lines to fix, each with your suggestion, and with what you could not judge. You cannot judge how the voice will sound.
