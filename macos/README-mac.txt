RETROBUTION PRICE INDEX - opening it on macOS

macOS blocks the app on first launch because it is not notarized.
Do this once, then it opens normally forever:

1. Open Terminal: press Cmd+Space, type "Terminal", press Enter.

2. Type exactly this, and leave a space at the end:

   xattr -dr com.apple.quarantine 

3. Drag the "Retrobution Price Index" folder from Finder into
   the Terminal window (its path is filled in automatically).

4. Press Enter.

5. Double-click "Retrobution Price Index" - it opens, and from
   then on it opens with a normal double-click every time.
