import sys, json, importlib
s = json.load(open(sys.argv[2])); want = bytes.fromhex(s["message_cbor_hex"])
sys.path.insert(0, sys.argv[1])
if 'seedsigner' in sys.argv[1]:
    from seedsigner.helpers.ur2.ur_decoder import URDecoder
else:
    from ur.ur_decoder import URDecoder
for name in ("A", "B"):
    d = URDecoder(); accepted = []
    for p in s[name]:
        try:
            ok = d.receive_part(p)
        except Exception as e:
            print(name, "RAISED on", p.split('/')[1], repr(e)); break
        accepted.append((p.split('/')[1], ok))
        if d.is_complete(): break
    rej = [k for k, ok in accepted if not ok and k.startswith('r')]
    res = d.result if d.is_success() else None
    print(name, "complete:", d.is_complete(), "success:", d.is_success(),
          "message ok:", (res.cbor == want) if res else None, "repair parts rejected:", len(rej), "after", len(accepted), "parts")
