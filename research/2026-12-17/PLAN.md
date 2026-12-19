# Caspian, the big version

**The page goes from "my coast, about 640 km² ±150" to "the whole sea, with a checked number".**
Your two later items are here: the tighter ±150 and 1995 check are steps 1 and 2, the whole Caspian is step 3.
Each step has a pass mark fixed before I see its result. If it fails, I log it and the page doesn't claim it.

## What I found tonight
- The ±150 is too pessimistic. Measured from the files on disk: about 560 to 740, not re-run yet.
- If both years are off the same way, it nearly cancels. The real risk is 1995 and 2026 being off by different amounts (about ±80).
- Reading more images does not fix that. Comparing the satellites with each other does.
- The whole Caspian fits on this Mac with today's recipe: about 195 images a year, about 13 hours for 1993 to 2026 (from 9 timed reads).
- I found no yearly whole-sea shoreline dataset and no interactive map of it. The gap looks open.

## Step 0. Save the evidence
- Copy tonight's scripts, numbers and findings into the Caspian repo, because the temp folder gets wiped. Log the findings in `LIMITS.md`.

## Step 1. Shrink the ±150
- Landsat 5 and 8 never flew together, but Landsat 7 overlapped both. I counted 103 and 722 image pairs taken within 8 days of each other.
- Measure how far apart each satellite draws the same shoreline, then correct for it. Rebuild the coast at 30 m instead of 60 m.
- Target: about ±50. Pass: the offset between satellites scatters by less than 30 m.

## Step 2. Outside check next to 1995
- European radar images from April and May 1996 cover 96% of the 1996 shoreline. I found none from 1995.
- Two radar satellites passed on 15 and 16 May 1996, and a clear Landsat image exists from 17 May. That is a fair three-way test.
- Start with one image: radar can confuse wet mud with water. Pass: radar and Landsat agree within one 60 m pixel.
- If it passes, 1996 is checked, and a 0.24 m step in sea level carries it to 1995. That step is worth about 60 km², so 1995 stays indirect.

## Step 3. The whole Caspian
- One overnight run, plugged in, then a whole-sea view on the page with north, middle and south tabs.
- No country names, borders or per-country numbers.
- The north is the hard part: storms there can move the edge 30 km in days. I use free hourly wind data to pick calm days, and more images per year.
- Pass: it reproduces our coast's 644 km² within 2%, and 2021 matches the ESA land map within one pixel in each basin.
- If the north fails, it ships with a wide range or not at all.

## Step 4. The heavy computation, in Rust
- Read all 3,420 Kura images since 1993, pair each with that day's sea level, and solve the ground height of every pixel with its uncertainty.
- Test it in Python on Kura first: about 20 GB, about 1 hour of download.
- Pass: at most 29 km² wrong on years it never saw. Today's height map gets 42; the best possible is about 16.
- Only if it passes, build the real solver in Rust on all cores: about 2.6 billion readings for the full coast. Python would crawl on that.
- It won't fix the forecast's total-area error, so I won't claim that.

## Step 5. The 1977 coast
- The sea was last this low around 1977. 68 fairly clear Landsat images of our coast exist from that year, free.
- Same sea level, 49 years apart: wherever the shoreline differs, the ground itself moved. The Kura delta should show it best.
- Risk: these images are blurrier and can sit in the wrong place. Pass: one image lines up with rocky Absheron within one pixel.

## Step 6. Put it on the page
- Whole-sea view, the new error range, the 1977 against today slider, and the radar check as a new exhibit.
- Same light look and colour meanings. All seven test suites pass before each commit. Nothing is pushed.

## Left out, and why
- Live wind and water simulation: it needs the depth below today's water, and both tries at that failed. NASA laser data might supply it; 946 files touch our area. I test one before promising anything.
- A bigger AI model: I found no proof that one beats our simple rule on 1995-era images.
- Go and C++: no job here that Rust or Python doesn't do better.

## Your calls
1. **Accounts:** will you make a free ESA account (needed for step 2) and a free NASA Earthdata account (laser depths)? Steps 1, 3, 4 and 5 need neither.
2. **Headline:** if step 1 gives a better number, may I change the 640? I would keep 1995 as the start and keep wet mud counted as land.
3. **Publishing:** now, or after step 3? I'd publish now and release the whole Caspian as the second version.

I'd run them in this order, with the step 3 download going overnight while I work on step 1.
