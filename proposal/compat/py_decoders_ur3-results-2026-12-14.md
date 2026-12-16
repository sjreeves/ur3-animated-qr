# Version 2 Python decoders against UR3 streams (December 14, 2026)

Decoders: foundation-ur-py a371f63 (`ur/`) and SeedSigner 2cd00e2 (`src/seedsigner/helpers/ur2`). Streams: `compat/streams_ur3.json` (seqLen 10), from `compat/make_streams_ur3.py`. Command, for each decoder:

```
python3 -I compat/py_decoders_ur3.py <decoder folder> compat/streams_ur3.json
```

## Output (identical for both decoders)

```
A: parts fed 30, complete False, message ok None, UR3 parts accepted 0, exceptions 0
B: parts fed 15, complete True, message ok True, UR3 parts accepted 0, exceptions 0
C: parts fed 11, complete True, message ok True, UR3 parts accepted 0, exceptions 0
```

* **A**, a UR3 stream alone (30 parts, three times seqLen): the decoder accepts none of them and never completes. No exception reaches the caller.
* **B**, a version 2 stream with five UR3 parts interleaved: completes with the right message after the ten version 2 parts. The UR3 parts are ignored.
* **C**, a UR3 part first, then a version 2 stream: completes with the right message after the ten version 2 parts. The UR3 part does not lock the decoder onto anything that blocks the real stream.

This matches what the source predicted, and confirms it with Base32 payloads. The guide's Section 6 records these two decoders as run with UR3 streams.
