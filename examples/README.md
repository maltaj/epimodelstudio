# Examples you can open without running any commands

## 1. School flu 1978 (a complete example, ready to fit)
1. Start the program (`start.bat`, or `./start.sh`) and open http://127.0.0.1:8000.
2. File > Import, and choose `school_flu_1978_project.json` from this folder.
3. Open the **Data** tab. The model (a closed SIR), the data (students in bed, 15 days), the noise (Gaussian, sd 15) and the fit settings are already there.
4. Under "4. How your data will be read", read the sentences, then tick "This is how my data should be read."
5. Press "Fit the model to the data" (a few minutes with the intervals on).

What to expect: ESTIMATED, with beta about 1.76 per day, gamma about 0.458 per day and about 0.62 infected at time zero. These agree with the published fit (arXiv:2211.03421; beta 0.00231 there is per person per day, which is 1.76 divided by the population of 763).

## 2. Load a data file yourself
`school_flu_1978.csv` (columns `day`, `in_bed`) is the same data as a plain file. Start from Model > Start a model with an SIR model, set the population to 763, the time unit to day under Setup, then Data tab > Choose a file. Map `in_bed` to the compartment I.

## 3. Ebola 2014 (Althaus, 2014): data only
`ebola_2014_guinea.csv`, `ebola_2014_sierra_leone.csv` and `ebola_2014_liberia.csv` hold cumulative reported cases and deaths. The published model needs a rate that decays with time, which this version cannot write, so the fit was reproduced from a script (see `validation/ebola_althaus_2014/`). Use these files to practise loading cumulative counts, not to repeat the paper in the interface.
