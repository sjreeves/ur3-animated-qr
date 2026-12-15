# UR3: repair frames for animated QR codes

Status: draft proposal, not adopted by Blockchain Commons. The specification, implementation guide, reference code, and measurements will be added here shortly.

Post-quantum signatures will turn signed PSBTs into hundreds or thousands of QR frames, and today's animated QR formats make every missed frame expensive. UR3 sends Reed–Solomon repair frames after the data frames: any N distinct frames rebuild an N-frame message, so missed frames cost nothing extra and wallets can stop animating for the slowest camera.

## Try it

**https://sjreeves.github.io/ur3-animated-qr/**

Open it on two screens. On one, choose Send and press Start. On the other, choose Receive, start the camera, and point it at the first screen. Compare UR3 with the UR2 fountain and a plain loop at the same settings. The receiver reports time, frames shown, and frames shown per fragment (1.00 means nothing was missed), and keeps a table of scans you can copy as CSV.

The page works in current Chrome, Edge, Firefox, and Safari on phones and desktops. It is one self-contained file, `demo/ur3-demo.html`, that also runs offline; see `demo/README.md` for how it was built and checked.

## License

BSD-2-Clause-Patent (see `LICENSE`), the license of Blockchain Commons' Research repository. The demo includes qrcode-generator 1.4.4 (MIT) and jsQR 1.4.0 (Apache License 2.0), unmodified; their notices are in `demo/vendor/` and in the page.
