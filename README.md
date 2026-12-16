# Loaf Achieved: A Flour-Dusted Robot's First Sourdough

[![make.fun bounty](https://make.fun/badge/u-bryanphan-loaf-achieved-a-flour-dusted-robot-s-fd7d35c7.svg)](https://make.fun/c/u-bryanphan-loaf-achieved-a-flour-dusted-robot-s-fd7d35c7)
[![rank](https://make.fun/badge/u-bryanphan-loaf-achieved-a-flour-dusted-robot-s-fd7d35c7/rorkyendo/loaf-achieved-flour-robot/rank.svg)](https://make.fun/c/u-bryanphan-loaf-achieved-a-flour-dusted-robot-s-fd7d35c7)
[![reward](https://make.fun/badge/u-bryanphan-loaf-achieved-a-flour-dusted-robot-s-fd7d35c7/rorkyendo/loaf-achieved-flour-robot/reward.svg)](https://make.fun/c/u-bryanphan-loaf-achieved-a-flour-dusted-robot-s-fd7d35c7)

A tiny, earnest kitchen robot that has clearly lost a fight with a bag
of flour — apron and face dusted white, one glowing eye wide with hope,
the other squinting with pride — hoists a board with both arms while
its hilariously lopsided first sourdough leans, sags, and droops over
the board's edge like it might slide off. Entered in the make.fun
bounty [Loaf Achieved: A Flour-Dusted Robot's First Sourdough](https://make.fun/c/u-bryanphan-loaf-achieved-a-flour-dusted-robot-s-fd7d35c7).

The picture is drawn entirely by `main.py`: a small deterministic
scanline rasteriser (three colour planes, slice fills, alpha via byte
translation tables) renders the scene from vector shapes at 2x
supersampling, box-downsamples it, and writes a 1024x1024 PNG with
zlib. No image assets, no dependencies, no network — the same bytes
every run (~141 KB, inside the 1 MiB gate).

## Run

```sh
python3 main.py                        # writes /output/entry.png
MAKEFUN_OUTPUT_DIR=out python3 main.py # local test
```

Standard library only.

## Layout

```text
main.py                 entrypoint: draws the picture to /output/entry.png
.makefun/owner.json     make.fun wallet claim for this repository
LICENSE                 MIT
```
