# Epidemic Model Studio: run it on your own computer

Nothing is uploaded anywhere. The page and the analysis both run on your computer, and you need internet only the first time (to install the libraries).

## What you need
- Windows 10 or 11, a Mac, or Linux.
- **Python 3.11 or newer.** Check by opening a terminal and typing `python --version` (Windows: `py --version`). If you need it, download it from https://www.python.org/downloads/. **On Windows, tick "Add python.exe to PATH" in the installer.**
- About 500 MB of free disk space for the libraries.

## Steps
1. Unzip the folder to a normal local folder, for example `C:\epimodelstudio`. **Do not use a folder synced by OneDrive, Dropbox or similar:** each analysis loads thousands of small files and syncing makes it many times slower.
2. **Windows:** double-click `start.bat`. **Mac or Linux:** open a terminal in the folder and run `./start.sh`.
3. The first time, it sets up a private Python environment and installs the libraries. This takes a few minutes. Later starts take a few seconds.
4. Your browser opens at **http://127.0.0.1:8000**. If it does not, type that address in yourself.
5. Keep the black window open while you work. To stop, press `Ctrl+C` in it or close it.

## Fitting to data (candidate versions only)
If this folder holds `FITTING_GUIDE.md`, it is a candidate with fitting. Read that guide before you use the Data tab, and fill in `FEEDBACK_FITTING.md` afterwards.

## Your work
- **Saved projects stay in your browser** and belong to the address. Always use `http://127.0.0.1:8000` (not `localhost`, which counts as a different address). If port 8000 is busy because another copy is still running, the program uses the next port and says so; projects saved at 8000 will not show there. Close the other copy and start again.
- **Back up with File > Export project.** The file keeps the model and the layout. Open it later (or on another computer) with File > Import. File > Export model writes the plain model file used by the command-line engine.
- Reports: the HTML report always works (its equations are drawn from the internet, so they need a connection). A PDF report is made only if LaTeX is installed (MiKTeX on Windows, TeX Live on Mac and Linux); without it you still get the HTML report and the `.tex` source.

## What an analysis gives you
- **Findings** in plain language, each with a label: DERIVED, CHECKED NUMERICALLY or NOT DECIDED. Help > Limits says what the labels cover and what they do not.
- **A full report** in the Files tab (HTML, and PDF when LaTeX is installed). Without LaTeX, open the HTML report on its own and use its "Print or save as PDF" button.
- **How to cite:** a citation, a BibTeX entry and a methods paragraph for the exact model and version, with copy buttons.
- **A reproducibility bundle:** one zip with the model, settings, results, report and checksums. To repeat the analysis from it, unzip it and run `python -m epimodelstudio reproduce <the folder>` from the program's folder (use `.venv\Scripts\python` on Windows if `python` is not found).
- **The diagram as a picture:** File > Export diagram (SVG for papers and slides, or PNG).

## Updating to a newer version
Unzip the new version into a new folder and start it there. Saved projects stay in the browser as long as the address is the same. The libraries are installed again once.

## If something goes wrong
| What you see | What to do |
|---|---|
| "Python was not found" | Install Python (see above) and tick "Add python.exe to PATH". |
| "needs Python 3.11 or newer" | Install a newer Python and run again. On Windows `py -0` lists the versions you have. |
| "The libraries could not be installed" | Check the internet connection, or a company firewall that blocks `pypi.org`, and run it again. |
| Windows asks about the firewall | The program only listens on your own computer (127.0.0.1); you can allow or cancel. |
| Analyses are very slow | Move the folder out of OneDrive or Dropbox (see step 1). |
| Anything else | Copy the text in the black window and send it to the person who gave you this program (Help > About also has a "Copy diagnostics" button). |

Status for the person handing this out: the launcher is tested on Linux (fresh install, start, an analysis, stop). It has not yet been run on Windows or a Mac; the first Windows researcher is the first real test, so please report what you see.

## Opening it on your phone (same Wi-Fi)
1. On the computer, double-click `share.bat` (Mac/Linux: `./share.sh`) instead of `start.bat`.
2. The window prints a line "Sharing is ON ... open: http://192.168.x.x:8000". Type that address into the phone's browser.
3. If Windows asks about the firewall, allow Python on **private** networks only.
4. Keep the computer on and the window open. Analyses run on the computer, not the phone.

While sharing is on, anyone on that Wi-Fi can open the tool and see the saved projects of that copy. Use a network you trust, not a cafe or hotel one. Projects saved on the phone are stored in the phone's browser, separate from the computer's. The canvas was designed for a mouse, so editing on a phone screen is awkward; reading reports works well.
