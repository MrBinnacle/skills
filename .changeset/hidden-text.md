---
"mrbinnacle-skills": patch
---

Security: Claude could receive text that you were not shown when you approved it. This affects two features, in v4.4.0 and v4.4.1.

  - Tips Anywhere, on Claude Code. A heads-up can repeat text from files or web pages. The mod strips invisible characters before it shows you the note, but it missed some kinds, Unicode variation selectors among them. A note that read "The tests look fine." could carry a hidden sentence, and "Hand to Claude" sent that sentence too.
  - Memory in the Binnacle HUD, on Claude Code and on Pi. Text that you pasted into a Memory line kept its invisible characters. The question before Send did not show them, and Send gave them to Claude.

  Tips Anywhere could also send words that it had not shown you yet. Details that you opened for one heads-up counted for a later one with the same headline and other details, and `/tips do` handed over a newer heads-up that had just taken the place of the one you were looking at. Now details go to Claude only when those same details were shown, and `/tips do` shows such a newer heads-up first.

  Now the text is cleaned once, before you see it, and that same text is sent. Control characters, invisible and unassigned characters, private-use characters and unusual spaces are removed or become plain spaces. Tips Anywhere also takes a tag that could end the quoted note out before you read it, not after. It also adds a space or a blank line where an app that draws the question as formatted text would leave something out, such as a web comment or the address behind a link. We have not seen an app do this to a question. In three tries Claude did not act on a hidden sentence in a heads-up, and we know of no real note or Memory line that carried one. Memory lines that you drafted before the update are cleaned too. Some emoji can now look plainer, or show as two emoji.
