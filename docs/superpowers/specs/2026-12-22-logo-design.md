# myhdl-numeric logo — design

**Intent.** Give myhdl-numeric its own identity for the 1.0 release instead
of reusing upstream MyHDL's chip logo (`doc/source/_static/myhdl_logo_header.png`).
The mark should say "MyHDL with fixed-point numeric types".

**Goals.** A mark built on the numeric idea; a wordmark; works in one colour;
legible as a 16 px favicon.
**Non-goals.** Brand guidelines, colour system for the docs theme.
**Anti-goals.** Anything that reads as a variant of MyHDL's chip logo.

**Approaches considered.**
- Nod to the chip (chip outline with a fixed-point motif): family resemblance,
  but reads as a variant. Not chosen.
- **Clean break** (chosen by the user): a bit-vector strip with a binary point.
  Distinctive and favicon-friendly; no visual tie to MyHDL.

**Design.**
- Mark: a row of eight square bit cells. The leftmost (sign bit) in a darker
  shade; a bold dot between cells five and six as the binary point, i.e. an
  `sfixba(8, 4, -3)`.
- Wordmark: "MyHDL" with "numeric" in a lighter weight, beside the mark.
- Colours: deep teal cells, amber binary point; a one-colour variant must still read.
- Deliverables: `logo.svg` (mark + wordmark), `logo-mark.svg` (square, mark only,
  for the favicon), PNG export at the docs header size.
- Placement: replaces `myhdl_logo_header.png` in `doc/source/_templates/layout.html`,
  set as `html_favicon`, and shown above the README title.

**Left to the builder.** Exact hues, proportions, font stack (system sans,
converted so the SVG needs no web font), how the square mark arranges the cells.
