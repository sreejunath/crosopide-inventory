====================================================================
  CROSOP INVENTORY & CROSOP DETECTIVE - CLEAN DELIVERY BUNDLE
  Powered by Crosopide Technologies (Innovating Beyond Limits)
====================================================================

INCLUDED FILES:
1. crosop inventory.exe
   - Standalone desktop application + embedded Store & Chairman web server (Port 5050).
   - Starts with an empty database (no sample data, no pre-seeded institutions).

2. Open_Store_Web_App.bat
   - Opens the Store Management Web App in dedicated app mode (http://localhost:5050/).

3. Open_Chairman_Detective.bat
   - Opens the Chairman & Leadership Web App in dedicated app mode (http://localhost:5050/detective).
   - Any device on the same Wi-Fi can also open: http://<HOST-LAN-IP>:5050/detective

4. crosop-detective.apk (v2.6.5, Release Build)
   - Android surveillance app for Chairman & Leadership.
   - Features Crosopide Technologies animated launch screen, one-time secured
     Chairman/Admin login persisted on the device, top Institute selector
     (All Institutes Total vs Individual Institute + assigned store keeper contact),
     and automatic in-app update detection + download/install.

--------------------------------------------------------------------
FIRST-TIME SETUP:
--------------------------------------------------------------------
1. Double-click "crosop inventory.exe".
   - It automatically starts the local server on port 5050 and opens the
     Crosop Store Web Application (http://localhost:5050/) directly in app mode.
2. Sign in with default Admin credentials:
   - Username: admin
   - Password: Admin*26
3. Set a new secure Admin password and click "Done", which opens
   Administration -> Organizations & Institutes.
4. Create Organizations, create Institutes under each Organization (each with
   its own separate SQLite database inside institutes_db/), and assign Staff
   under each Institute (or complete the quick First-Time Setup wizard).
5. Staff users log in at http://<HOST-LAN-IP>:5050/ with their assigned
   username & password and are locked strictly to their institute's database.
6. Chairman & Leadership can monitor all institutes or any individual institute
   via the Chairman Web App (/detective — secured login required each visit)
   or the Android APK (crosop-detective.apk — one-time secured login).
   Admin can create dedicated Chairman accounts in Administration -> Staff & Assignments,
   or sign in with Administrator credentials.
7. Forgot Username / Password:
   - Click "Forgot Username or Password?" on the Web Login page, or click
     "Forgot Login / Host Recovery Key" in the Crosop Server Hub window/tray
     on the host PC to view usernames, copy the 6-digit Recovery Key, or reset Admin.
====================================================================

