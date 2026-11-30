# CROSOP INVENTORY & CROSOP DETECTIVE
### Engineered by Crosopide Technologies

**Crosop Inventory** is a specialized college store management software engineered for inventory tracking, billing counter operations, staff administration, and comprehensive anti-paper loss surveillance.

It works seamlessly alongside **Crosop Detective**, a mobile surveillance application tailored for college authorities, chairmen, and management on the same local network.

---

## 📁 Project Architecture & Components

```
c:\Users\Administrator\Desktop\crosop-inventory\
├── dist\
│   └── crosop inventory\
│       ├── crosop inventory.exe          <-- Standalone Production Windows Executable
│       └── ... (bundled dependencies)
├── src\
│   ├── database.py                       <-- SQLite schema, salted hashing, queries
│   ├── time_sync.py                      <-- Google Time Server (HTTPS & NTP) synchronization
│   ├── server.py                         <-- Embedded LAN API & Web server for mobile app
│   ├── static\mobile\                    <-- 'crosop-detective' Mobile Web/PWA App
│   │   ├── index.html
│   │   ├── app.js
│   │   ├── style.css
│   │   ├── manifest.json
│   │   └── icon-192.png / icon-512.png
│   ├── ui\                               <-- PySide6 Enterprise Blue & White Desktop GUI
│   │   ├── theme.py                      <-- Corporate Blue & White stylesheet (No AI look)
│   │   ├── splash.py                     <-- Animated startup splash screen
│   │   ├── login_dialog.py               <-- Authentication & mandatory password change
│   │   ├── admin_panel.py                <-- Dedicated Top Admin Panel
│   │   ├── pos_tab.py                    <-- POS Sales & Billing counter
│   │   ├── paper_tab.py                  <-- Anti-Paper Loss & Photocopy audit counter
│   │   ├── inventory_tab.py              <-- Stock levels & Excel import/export
│   │   ├── requests_tab.py               <-- Staff item restock requests
│   │   └── transactions_tab.py           <-- Custom date transaction filter & reporting
│   └── main.py                           <-- Desktop application entrypoint
├── crosop_detective_mobile\              <-- Full Flutter Mobile App Project
│   ├── lib\main.dart                     <-- Flutter dart source code (Elderly UI, Calling, API)
│   └── pubspec.yaml
├── sample_inventory_template.xlsx        <-- Excel bulk import template ready to use
├── build_exe.py                          <-- PyInstaller automated compiler script
└── crosop_inventory.ico                  <-- Windows Application Icon
```

---

## 🚀 How to Run the Desktop Executable (`crosop inventory`)

### Option A: Launch Pre-Compiled Executable Directly
Open and run:
`c:\Users\Administrator\Desktop\crosop-inventory\dist\crosop inventory\crosop inventory.exe`

### Option B: Run from Source
```powershell
python src\main.py
```

### Initial Credentials
| Role | Username | Default Password | Notes |
|---|---|---|---|
| **Admin** | `admin` | `admin` | **Requires changing password upon initial login** |
| **Staff** | `staff` | `staff123` | Default counter operator |

---

## 🌟 Key Features of `crosop inventory` (Desktop)

### 1. Animated Corporate Splash Screen
- Launches with an animated startup screen: **"CROSOP INVENTORY by Crosopide Technologies"**.
- Displays smooth animated progress loading the database, synchronizing with Google atomic time, and launching the surveillance bridge.

### 2. Time & Date Synchronization (Google Time Server)
- Connected to Google Time Server (`https://www.google.com` & `time.google.com:123`).
- Prevents staff or users from tampering with local computer clock or backdating sales.
- Live clock display in top header badge with sync status.

### 3. Anti-Paper Loss & Photocopy Counter (Specialized Solution)
College stores frequently suffer unaccounted paper and photocopy loss. Crosop Inventory solves this with two dedicated channels:
1. **Student & Staff (Personal Use - PAID)**:
   - Billed at the official store rate (configured by Admin, e.g. ₹1.50 per copy).
   - Payment modes supported: Cash, UPI, Card.
   - Automatically deducts sheets from store paper stock.
2. **Staff (College / Institutional Use - FREE / AUDITED)**:
   - Zero charge, but requires mandatory accountability entries:
     - **Staff Member Name**
     - **Department** (e.g. Computer Science, Exam Cell, Library, Principal Office, etc.)
     - **Number of Copies**
     - **Purpose / Reason** (e.g. Test Question Papers, Lab Practical Sheets, Official Circular)
   - Real-time audit log displays who took paper, how much, and why.
   - Eliminates unexplained paper inventory shortages.

### 4. Inventory Management (Easy Manual Entry + Bulk Excel Import/Export)
- Status badges: **In Stock**, **Low Stock (⚠️)**, **Out of Stock (❌)**.
- Single item entry form with validation.
- **Bulk Excel Import (.xlsx)**: Staff can upload supplier/store spreadsheets. Automatically updates quantities or adds new items.
- **Export to Excel**: Download the complete catalog to `.xlsx` with one click.
- **Download Sample Template**: Comes with pre-configured headers and example rows.

### 5. Billing / POS Counter
- Quick search by name or barcode/code.
- Multi-item billing cart with real-time stock limits.
- Supports **Cash**, **UPI**, **Card**, and **College Account**.
- Generates and displays printable receipt breakdown.

### 6. Staff Item Request Portal
- Staff members can request new stationery or items to be restocked.
- Notes quantity, urgency level (Normal, High, Urgent), and justification.
- Admin reviews, approves, or marks restocked in the Admin Panel.

### 7. Custom Date Transaction Filter & Analytics
- Filter sales and copy transactions by **From Date** to **To Date**.
- Filter by payment mode and transaction type.
- Instant calculation of total revenue, transactions count, paid copies, and official copies.
- Export filtered transactions ledger directly to Excel (.xlsx).

### 8. Dedicated Top Admin Panel
- Located prominently at the top bar (`⚙️ ADMIN PANEL`).
- Password protected (requires admin verification).
- Capabilities:
  - Add staff accounts with customized login credentials and phone numbers.
  - Set Cost Per Copy (₹).
  - Set Total Paper Stock in store (sheets).
  - Configure Store Keeper Name and Phone Number.
  - LAN Server Configuration: View local IP address, change port, and view live QR Code.
  - Review and approve staff restock requests.
  - Change Admin Password.

---

## 📱 How to Use `crosop-detective` (Mobile Surveillance App)

`crosop-detective` is engineered specifically for **College Chairmen, Trustees, Directors, and Store Auditors** to monitor store transactions live from their mobile devices over the campus Wi-Fi network.

### 1. Zero-Install Mobile PWA (Instant Access)
1. Ensure the smartphone is connected to the same Wi-Fi / Local Network as the desktop computer.
2. Click **"📱 Mobile QR"** in the top header of `crosop inventory.exe`.
3. Point your smartphone camera at the QR code on the desktop screen.
4. The **Crosop Detective** portal opens immediately!
5. Tap **"Add to Home Screen"** in the mobile browser to install it as an app with the official icon.

### 2. Built for Elderly & Chairman Accessibility
- **High-Contrast Blue & White Palette**: Sharp, clean readability with strictly no AI or confusing elements.
- **Font Size Adjuster in Settings**:
  - **Normal** (16px)
  - **Large** (20px)
  - **Extra Large / Chairman Mode** (24px) for comfortable reading without glasses.
- **1-Tap Direct Call to Store Keeper**:
  - Prominent green **"📞 Call Store Keeper"** button on the header and dashboard.
  - Instantly opens the phone dialer with the Store Keeper's phone number set by Admin.

### 3. Mobile Surveillance Capabilities
- **Live Transactions Feed**: Real-time log of every sale and photocopy happening at the counter.
- **Paper & Copy Loss Audit**:
  - Check how many sheets were sold for personal paid use vs taken for college institutional use.
  - View exact staff member names, departments, and reasons for free copies.
  - Date filter to review any previous day's paper consumption.
- **Urgent Stock Alerts**:
  - **RED BANNER**: Immediate alert for Out of Stock items.
  - **AMBER BANNER**: Warning for Low Stock items nearing depletion.
- **Review Staff Requests**:
  - Monitor what items faculties and staff have requested for restocking.

### 4. Standalone Flutter Mobile App Project
The complete Flutter native mobile application project is also included in `crosop_detective_mobile/`:
- Open in **Android Studio** (`C:\Program Files\Android\Android Studio`).
- Source code in `crosop_detective_mobile/lib/main.dart`.
- Includes full state management, LAN auto-connection, shared preferences, and `url_launcher` phone dialer.

---

## 🔒 Security & Reverse Engineering Hardening
- **Password Protection**: Passwords stored using SHA-256 with cryptographic salt.
- **Database Safety**: Local SQLite database with WAL (Write-Ahead Logging) and foreign key integrity.
- **Tamper Resistance**: Bundled into standalone Windows binary via PyInstaller with bytecode compilation (`-O`), stripped debugging symbols, and embedded static assets.
- **Google Atomic Time Sync**: Prevents clock manipulation or fraudulent transaction backdating.

---
*Developed by Crosopide Technologies for Modern Institutional Store Administration.*

