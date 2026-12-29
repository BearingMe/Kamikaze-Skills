# Turn a script into lines

Write `lines.txt`: one block of the script per line, in order. The words stay the author's. You change how they are written, so that they are said right.

1. **One block, one line.** One idea or paragraph, usually 5 to 20 seconds. Long lines lose sentences. Keep a question and its answer together.
2. **Write what is said.** Numbers, money, dates, times, percentages, units and symbols become words, in the language of the script: `R$ 1.299,90` is "mil duzentos e noventa e nove reais e noventa centavos". Respell a name or an acronym only if a take gets it wrong.
3. **Punctuate for the voice.** A comma is a breath and a full stop is a stop. Put asides between commas, not brackets. A short sentence after a long one gets the weight.
4. **Put the pauses where the meaning needs them.** `<|prosody:pause|>` before a reveal, `<|prosody:long_pause|>` where silence is part of the story. Few: a pause at every stop sounds mechanical. With some voices a `long_pause` never ends. Then leave it out, and make the pause when the takes are joined.
5. **Give a line at most one emotion,** at the start of the sentence that needs it, and only when the line needs more than the voice clip already gives. Decide what the speaker is doing in that line, such as confessing, warning or teasing, then pick the tag from [tags.md](../references/tags.md). Add `<|prosody:expressive_high|>` at a turn or at the ending.
6. **Read the lines in order.** Neighbours should not jump between opposite emotions unless the story does.

```text
<|emotion:contemplation|>Twelve people. <|prosody:pause|> In all of history, only twelve have walked on another world.
<|emotion:determination|><|prosody:expressive_high|>But the sky <|prosody:pause|> never stopped calling.
And that is where our story begins.
```

If a sentence is hard to say, tell the user and suggest a wording. Don't change it by yourself.
