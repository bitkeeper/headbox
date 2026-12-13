# AutoEq test data

A few files of the [AutoEq](https://github.com/jaakkopasanen/AutoEq) results (MIT license,
Jaakko Pasanen), so the tests need no clone and no internet:

- `results/`: the same layout as AutoEq's `results/`. `README.md` has the header and some lines of
  the recommended list; three results have their `ParametricEQ.txt`.
- `files/`: the Rtings measurement of the Sennheiser HD 800 S (not in the recommended list, the
  values of the phase 1 profile) and files made from it for the filter check:
  - `broken`: the high shelf changed to a peaking filter (9 PK): refused;
  - `no HSC`: without the high shelf (1 LSC, 8 PK): band 10 disabled;
  - `5 filters`: 1 LSC and 4 PK: bands 6 – 10 disabled;
  - `2 LSC`: two low shelves: refused; `LP`: a low pass filter: refused.
