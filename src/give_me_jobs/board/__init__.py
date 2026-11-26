"""The Job board: a page served on the Candidate's own machine, and the JSON interface it reads.

`model` computes what the board shows from the tracker (columns, cards, the header) in the glossary's words;
`server` serves the page and the interface on the loopback address only, and starts or reuses the board for
`gmj ui`."""
