// Timing from the narration. No looks here: draw the result however the video needs.
import {useCurrentFrame, useVideoConfig} from 'remotion';

export type Word = {word: string; start: number; end: number}; // seconds

const plain = (text: string) => text.toLowerCase().replace(/[^\p{L}\p{N}]/gu, '');

/** When a phrase is said, in seconds. Fails if it is never said. `nth` picks a repeated phrase, from 1. */
export const cue = (words: Word[], phrase: string, edge: 'start' | 'end' = 'start', nth = 1): number => {
  const wanted = phrase.split(/\s+/).map(plain).filter(Boolean);
  for (let i = 0; wanted.length && i + wanted.length <= words.length; i++) {
    if (wanted.every((w, k) => plain(words[i + k].word) === w) && --nth === 0) {
      return edge === 'start' ? words[i].start : words[i + wanted.length - 1].end;
    }
  }
  throw new Error(`"${phrase}" is not in the narration`);
};

/** The first frame at or after a time. Rounding down would show the caption before for one frame. */
export const toFrame = (seconds: number, fps: number): number => Math.ceil(seconds * fps - 0.01);

/** Captions: groups of up to `max` words, also split at pauses and at the end of a sentence. */
export const groupWords = (words: Word[], max = 3, pause = 0.3): Word[][] => {
  const groups: Word[][] = [];
  for (const word of words) {
    const group = groups.at(-1);
    const last = group?.at(-1);
    const money = last && /[$€£¥]$/.test(last.word); // never "R$" without its number
    if (!group || !last || (!money && (group.length >= max || word.start - last.end >= pause || /[.?!…]["'”’)»]*$/.test(last.word)))) {
      groups.push([word]);
    } else {
      group.push(word);
    }
  }
  return groups;
};

/**
 * The caption to draw now and the index of the word being said, or null in a pause.
 * `offset` is where this component's Sequence starts in the narration, in seconds.
 */
export const useCaption = (groups: Word[][], {offset = 0, hold = 0.3} = {}): {words: Word[]; active: number} | null => {
  const {fps} = useVideoConfig();
  const now = useCurrentFrame() / fps + offset + 0.001;
  const index = groups.findLastIndex((group) => group[0].start <= now);
  if (index < 0) return null;
  const words = groups[index];
  if (now >= words[words.length - 1].end + hold) return null;
  return {words, active: words.findLastIndex((word) => word.start <= now)};
};
