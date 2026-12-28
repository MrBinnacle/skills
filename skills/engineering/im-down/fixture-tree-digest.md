# Tree digest fixture

The TypeScript and Python tests build this tree and must both get these digests.

```json
{
  "about": "One tree, one digest. The Python and the TypeScript tests both build this tree and must both get this value. 'plain' is the value without the link and the executable bit, which Windows does not have. 'linked' is the first tree once its folder 'untouched' is renamed 'moved' and 'untouched' is a link to 'moved'.",
  "committed": [
    {"path": ".gitignore", "hex": "69676e6f7265642e7478740a"},
    {"path": "a file.txt", "hex": "6f6e650a"},
    {"path": "naïve.txt", "hex": "6f6e650a"},
    {"path": "gone.txt", "hex": "6f6e650a"},
    {"path": "picture.bin", "hex": "00ff0d0a1a"},
    {"path": "tool.sh", "hex": "23212f62696e2f73680a"},
    {"path": "untouched/deep.txt", "hex": "736d650a"}
  ],
  "staged": [{"path": "staged.txt", "hex": "7374616765640a"}],
  "changed": [
    {"path": "a file.txt", "hex": "74776f0d0a"},
    {"path": "naïve.txt", "hex": "c3bc0a"},
    {"path": "picture.bin", "hex": "00fe0d0a1a00"},
    {"path": "staged.txt", "hex": "656469746564206166746572"},
    {"path": "new folder/größe.txt", "hex": "6e65770a"},
    {"path": "ignored.txt", "hex": "6e6f7420726561640a"},
    {"path": "packets/20260101T000000Z-aaaa.md", "hex": "6e6f7420726561640a"}
  ],
  "deleted": ["gone.txt"],
  "executable": ["tool.sh"],
  "link": {"path": "a link", "to": "a file.txt"},
  "excludes": ["packets"],
  "digest": "v1:969f372043383e639bc94dbfc339b42e5b3932a07494c57b6d2c6e4b717e47cd",
  "plain": "v1:c697756cab26a6a0b05f366252392f730a120d4863c3391d0aa9173717d3ec54",
  "linked": "v1:91651303167464daccf8fb120ac395b2c8122ce67dd7cd37ea4f46d647ca7bc2"
}
```
