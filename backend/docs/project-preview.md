# Project preview

The **Try it** tab runs the program of a chat for its user. `project_preview.py`
owns the run, and `project_browser.py` owns the browser that shows the page.

- **One thread keeps the container and the browser of a run.** The run lives in
  the Gateway process, so its routes refuse a Gateway with several workers. The
  events come from outside: check each one before it reaches the page.
- **The page's code runs in the Gateway's browser, never in the user's.** Send
  pictures, not markup. The network rules are those of `project_browser.py`. Run
  its live leak test after a change to either module.

See [Running a program from a chat](CONFIGURATION.md#running-a-program-from-a-chat)
for the settings.
