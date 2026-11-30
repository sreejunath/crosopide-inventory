import 'dart:async';
import 'dart:convert';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:http/http.dart' as http;
import 'package:shared_preferences/shared_preferences.dart';
import 'package:url_launcher/url_launcher.dart';
import 'package:intl/intl.dart';

const MethodChannel _updaterChannel = MethodChannel('com.crosopide.crosop_detective/updater');
const String kFallbackAppVersion = '2.6.5';
const int kFallbackBuildCode = 265;

class ChairmanSession {
  static String token = '';
  static String username = '';
  static String fullName = '';
  static String role = '';
  static VoidCallback? onUnauthorized;

  static Map<String, String> headers([Map<String, String>? extra]) {
    final h = <String, String>{};
    if (token.isNotEmpty) {
      h['X-Auth-Token'] = token;
    }
    if (extra != null) h.addAll(extra);
    return h;
  }

  static Future<http.Response> get(Uri uri, {Duration timeout = const Duration(seconds: 5)}) async {
    final res = await http.get(uri, headers: headers()).timeout(timeout);
    if (res.statusCode == 401 && token.isNotEmpty) {
      onUnauthorized?.call();
    }
    return res;
  }

  static Future<void> openReport(
    BuildContext context,
    String baseUrl,
    String path, [
    Map<String, String> queryParams = const {},
  ]) async {
    final qp = <String, String>{};
    queryParams.forEach((k, v) {
      if (v.isNotEmpty) qp[k] = v;
    });
    if (token.isNotEmpty) qp['auth_token'] = token;
    final uri = Uri.parse('$baseUrl$path').replace(queryParameters: qp.isEmpty ? null : qp);
    try {
      final ok = await launchUrl(uri, mode: LaunchMode.externalApplication);
      if (!ok && context.mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('Could not open browser for report download')),
        );
      }
    } catch (e) {
      if (context.mounted) {
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('Export failed: $e')));
      }
    }
  }
}

Widget _buildExportActionPills({
  required VoidCallback onExcel,
  required VoidCallback onPdf,
}) {
  return Wrap(
    spacing: 6,
    runSpacing: 6,
    children: [
      ElevatedButton.icon(
        onPressed: onExcel,
        icon: const Icon(Icons.table_view, size: 15),
        label: const Text('Excel', style: TextStyle(fontSize: 11.5, fontWeight: FontWeight.w800)),
        style: ElevatedButton.styleFrom(
          backgroundColor: const Color(0xFF059669),
          foregroundColor: Colors.white,
          padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
          minimumSize: const Size(0, 32),
          tapTargetSize: MaterialTapTargetSize.shrinkWrap,
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(8)),
        ),
      ),
      ElevatedButton.icon(
        onPressed: onPdf,
        icon: const Icon(Icons.picture_as_pdf, size: 15),
        label: const Text('PDF', style: TextStyle(fontSize: 11.5, fontWeight: FontWeight.w800)),
        style: ElevatedButton.styleFrom(
          backgroundColor: const Color(0xFFC2410C),
          foregroundColor: Colors.white,
          padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
          minimumSize: const Size(0, 32),
          tapTargetSize: MaterialTapTargetSize.shrinkWrap,
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(8)),
        ),
      ),
    ],
  );
}

void main() {
  runApp(const CrosopDetectiveApp());
}

class CrosopDetectiveApp extends StatefulWidget {
  const CrosopDetectiveApp({super.key});

  @override
  State<CrosopDetectiveApp> createState() => _CrosopDetectiveAppState();
}

class _CrosopDetectiveAppState extends State<CrosopDetectiveApp> {
  double _fontScale = 1.2; // Default to larger font for chairman
  String _serverIp = '192.168.1.56';
  int _serverPort = 5050;
  bool _showSplash = true;
  bool _prefsLoaded = false;
  bool _isAuthenticated = false;

  @override
  void initState() {
    super.initState();
    ChairmanSession.onUnauthorized = _handleSessionExpired;
    _loadPreferences();
  }

  Future<void> _loadPreferences() async {
    final prefs = await SharedPreferences.getInstance();
    final savedToken = prefs.getString('chairman_auth_token') ?? '';
    ChairmanSession.token = savedToken;
    ChairmanSession.username = prefs.getString('chairman_username') ?? '';
    ChairmanSession.fullName = prefs.getString('chairman_full_name') ?? '';
    ChairmanSession.role = prefs.getString('chairman_role') ?? '';
    if (!mounted) return;
    setState(() {
      _fontScale = prefs.getDouble('font_scale') ?? 1.2;
      _serverIp = prefs.getString('server_ip') ?? '192.168.1.56';
      _serverPort = prefs.getInt('server_port') ?? 5050;
      _isAuthenticated = savedToken.isNotEmpty;
      _prefsLoaded = true;
    });
  }

  Future<void> _handleLoginSuccess(String token, Map<String, dynamic> user, String ip, int port) async {
    final prefs = await SharedPreferences.getInstance();
    final uname = (user['username'] ?? '').toString();
    final fname = (user['full_name'] ?? uname).toString();
    final urole = (user['role'] ?? 'chairman').toString();
    await prefs.setString('chairman_auth_token', token);
    await prefs.setString('chairman_username', uname);
    await prefs.setString('chairman_full_name', fname);
    await prefs.setString('chairman_role', urole);
    await prefs.setString('server_ip', ip);
    await prefs.setInt('server_port', port);
    ChairmanSession.token = token;
    ChairmanSession.username = uname;
    ChairmanSession.fullName = fname;
    ChairmanSession.role = urole;
    if (!mounted) return;
    setState(() {
      _serverIp = ip;
      _serverPort = port;
      _isAuthenticated = true;
    });
  }

  Future<void> _handleLogout() async {
    final tok = ChairmanSession.token;
    final ip = _serverIp;
    final port = _serverPort;
    if (tok.isNotEmpty) {
      try {
        await http.post(
          Uri.parse('http://$ip:$port/api/auth/chairman-logout'),
          headers: {'X-Auth-Token': tok},
        ).timeout(const Duration(seconds: 2));
      } catch (_) {}
    }
    await _clearSavedSession();
  }

  Future<void> _handleSessionExpired() async {
    await _clearSavedSession();
  }

  Future<void> _clearSavedSession() async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.remove('chairman_auth_token');
    await prefs.remove('chairman_username');
    await prefs.remove('chairman_full_name');
    await prefs.remove('chairman_role');
    ChairmanSession.token = '';
    ChairmanSession.username = '';
    ChairmanSession.fullName = '';
    ChairmanSession.role = '';
    if (!mounted) return;
    setState(() {
      _isAuthenticated = false;
    });
  }

  void _updateFontScale(double scale) async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.setDouble('font_scale', scale);
    setState(() {
      _fontScale = scale;
    });
  }

  void _updateServerConfig(String ip, int port) async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString('server_ip', ip);
    await prefs.setInt('server_port', port);
    setState(() {
      _serverIp = ip;
      _serverPort = port;
    });
  }

  @override
  Widget build(BuildContext context) {
    Widget homeScreen;
    if (_showSplash || !_prefsLoaded) {
      homeScreen = CrosopideSplashScreen(
        onFinished: () {
          if (mounted) setState(() => _showSplash = false);
        },
      );
    } else if (!_isAuthenticated) {
      homeScreen = ChairmanLoginScreen(
        initialIp: _serverIp,
        initialPort: _serverPort,
        onLoginSuccess: _handleLoginSuccess,
      );
    } else {
      homeScreen = MainNavigationScreen(
        serverIp: _serverIp,
        serverPort: _serverPort,
        fontScale: _fontScale,
        onFontScaleChanged: _updateFontScale,
        onServerConfigChanged: _updateServerConfig,
        onLogout: _handleLogout,
      );
    }

    return MaterialApp(
      title: 'Crosop Detective',
      debugShowCheckedModeBanner: false,
      theme: ThemeData(
        useMaterial3: true,
        primaryColor: const Color(0xFFC2410C),
        scaffoldBackgroundColor: const Color(0xFFFAF9F7),
        colorScheme: ColorScheme.fromSeed(
          seedColor: const Color(0xFFC2410C),
          primary: const Color(0xFFC2410C),
          secondary: const Color(0xFF9A3412),
        ),
        appBarTheme: const AppBarTheme(
          backgroundColor: Color(0xFFC2410C),
          foregroundColor: Colors.white,
          elevation: 2,
        ),
      ),
      builder: (context, child) {
        return MediaQuery(
          data: MediaQuery.of(context).copyWith(
            textScaler: TextScaler.linear(_fontScale),
          ),
          child: child!,
        );
      },
      home: homeScreen,
    );
  }
}

// ---------------- CROSOPIDE TECHNOLOGIES ANIMATED SPLASH SCREEN ----------------
class CrosopideSplashScreen extends StatefulWidget {
  final VoidCallback onFinished;
  const CrosopideSplashScreen({super.key, required this.onFinished});

  @override
  State<CrosopideSplashScreen> createState() => _CrosopideSplashScreenState();
}

class _CrosopideSplashScreenState extends State<CrosopideSplashScreen> with TickerProviderStateMixin {
  late final AnimationController _pulseCtrl;
  late final AnimationController _progressCtrl;

  @override
  void initState() {
    super.initState();
    _pulseCtrl = AnimationController(vsync: this, duration: const Duration(milliseconds: 1200))
      ..repeat(reverse: true);
    _progressCtrl = AnimationController(vsync: this, duration: const Duration(milliseconds: 1800))
      ..addStatusListener((status) {
        if (status == AnimationStatus.completed) {
          widget.onFinished();
        }
      })
      ..forward();
  }

  @override
  void dispose() {
    _pulseCtrl.dispose();
    _progressCtrl.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: Container(
        width: double.infinity,
        height: double.infinity,
        decoration: const BoxDecoration(
          gradient: RadialGradient(
            center: Alignment.center,
            radius: 1.0,
            colors: [Color(0xFFFFFFFF), Color(0xFFFFF7ED)],
          ),
        ),
        child: SafeArea(
          child: Padding(
            padding: const EdgeInsets.symmetric(horizontal: 28),
            child: Column(
              mainAxisAlignment: MainAxisAlignment.center,
              children: [
                AnimatedBuilder(
                  animation: _pulseCtrl,
                  builder: (context, child) {
                    final scale = 0.92 + (_pulseCtrl.value * 0.14);
                    final glowAlpha = 0.25 + (_pulseCtrl.value * 0.45);
                    return Stack(
                      alignment: Alignment.center,
                      children: [
                        Transform.scale(
                          scale: scale,
                          child: Container(
                            width: 210,
                            height: 210,
                            decoration: BoxDecoration(
                              shape: BoxShape.circle,
                              gradient: RadialGradient(
                                colors: [
                                  const Color(0xFFEA580C).withValues(alpha: glowAlpha),
                                  const Color(0xFFEA580C).withValues(alpha: 0.0),
                                ],
                              ),
                            ),
                          ),
                        ),
                        child!,
                      ],
                    );
                  },
                  child: Container(
                    padding: const EdgeInsets.all(6),
                    decoration: BoxDecoration(
                      borderRadius: BorderRadius.circular(16),
                      border: Border.all(color: const Color(0xFFFED7AA)),
                      boxShadow: [
                        BoxShadow(
                          color: const Color(0xFFEA580C).withValues(alpha: 0.22),
                          blurRadius: 24,
                          spreadRadius: 2,
                        ),
                      ],
                    ),
                    child: ClipRRect(
                      borderRadius: BorderRadius.circular(12),
                      child: Image.asset(
                        'assets/crosopide_logo.jpg',
                        width: 220,
                        fit: BoxFit.contain,
                        errorBuilder: (_, _, _) => const Icon(Icons.shield_rounded, size: 72, color: Color(0xFFEA580C)),
                      ),
                    ),
                  ),
                ),
                const SizedBox(height: 22),
                const Text(
                  'CROSOP DETECTIVE',
                  textAlign: TextAlign.center,
                  style: TextStyle(
                    fontSize: 22,
                    fontWeight: FontWeight.w900,
                    letterSpacing: 2.5,
                    color: Color(0xFF0F172A),
                  ),
                ),
                const SizedBox(height: 8),
                Container(
                  padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 4),
                  decoration: BoxDecoration(
                    color: const Color(0xFFFFF7ED),
                    borderRadius: BorderRadius.circular(20),
                    border: Border.all(color: const Color(0xFFFDBA74)),
                  ),
                  child: const Text(
                    'CHAIRMAN SURVEILLANCE SUITE',
                    style: TextStyle(
                      color: Color(0xFFC2410C),
                      fontSize: 10.5,
                      fontWeight: FontWeight.w800,
                      letterSpacing: 1.4,
                    ),
                  ),
                ),
                const SizedBox(height: 10),
                const Text(
                  'BY CROSOPIDE TECHNOLOGIES • INNOVATING BEYOND LIMITS',
                  textAlign: TextAlign.center,
                  style: TextStyle(
                    fontSize: 10,
                    fontWeight: FontWeight.w700,
                    letterSpacing: 1.4,
                    color: Color(0xFF64748B),
                  ),
                ),
                const SizedBox(height: 28),
                AnimatedBuilder(
                  animation: _progressCtrl,
                  builder: (context, _) {
                    final pct = _progressCtrl.value;
                    final msg = pct < 0.4
                        ? 'Connecting Multi-Institute Databases...'
                        : (pct < 0.8 ? 'Loading Sales, Profit & Paper Audits...' : 'Launching Crosop Detective...');
                    return Column(
                      children: [
                        ClipRRect(
                          borderRadius: BorderRadius.circular(4),
                          child: LinearProgressIndicator(
                            value: pct,
                            minHeight: 6,
                            backgroundColor: const Color(0xFFFFEDD5),
                            valueColor: const AlwaysStoppedAnimation<Color>(Color(0xFFEA580C)),
                          ),
                        ),
                        const SizedBox(height: 10),
                        Text(
                          msg,
                          style: const TextStyle(fontSize: 11, color: Color(0xFF475569), fontFamily: 'monospace'),
                        ),
                      ],
                    );
                  },
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

class ChairmanLoginScreen extends StatefulWidget {
  final String initialIp;
  final int initialPort;
  final Future<void> Function(String token, Map<String, dynamic> user, String ip, int port) onLoginSuccess;

  const ChairmanLoginScreen({
    super.key,
    required this.initialIp,
    required this.initialPort,
    required this.onLoginSuccess,
  });

  @override
  State<ChairmanLoginScreen> createState() => _ChairmanLoginScreenState();
}

class _ChairmanLoginScreenState extends State<ChairmanLoginScreen> {
  final _userCtrl = TextEditingController();
  final _passCtrl = TextEditingController();
  late final TextEditingController _ipCtrl;
  late final TextEditingController _portCtrl;
  bool _loading = false;
  bool _showServerCfg = false;
  bool _obscure = true;
  String? _errorMsg;

  @override
  void initState() {
    super.initState();
    _ipCtrl = TextEditingController(text: widget.initialIp);
    _portCtrl = TextEditingController(text: widget.initialPort.toString());
  }

  @override
  void dispose() {
    _userCtrl.dispose();
    _passCtrl.dispose();
    _ipCtrl.dispose();
    _portCtrl.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    final u = _userCtrl.text.trim();
    final p = _passCtrl.text.trim();
    final ip = _ipCtrl.text.trim();
    final port = int.tryParse(_portCtrl.text.trim()) ?? 5050;
    if (u.isEmpty || p.isEmpty || ip.isEmpty) {
      setState(() => _errorMsg = 'Please enter username, password, and server IP.');
      return;
    }
    setState(() {
      _loading = true;
      _errorMsg = null;
    });
    try {
      final res = await http
          .post(
            Uri.parse('http://$ip:$port/api/auth/chairman-login'),
            headers: {'Content-Type': 'application/json'},
            body: json.encode({'username': u, 'password': p, 'client_type': 'chairman_mobile'}),
          )
          .timeout(const Duration(seconds: 6));
      final data = json.decode(res.body) as Map<String, dynamic>;
      if (res.statusCode == 200 && data['success'] == true && data['token'] != null) {
        await widget.onLoginSuccess(
          data['token'].toString(),
          (data['user'] as Map<String, dynamic>?) ?? {'username': u},
          ip,
          port,
        );
      } else {
        setState(() => _errorMsg = (data['error'] ?? 'Invalid Chairman credentials').toString());
      }
    } catch (e) {
      setState(() {
        _errorMsg = 'Could not reach server at http://$ip:$port. Check Wi-Fi & Server IP.';
        _showServerCfg = true;
      });
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: const Color(0xFFFAF9F7),
      body: SafeArea(
        child: Center(
          child: SingleChildScrollView(
            padding: const EdgeInsets.all(20),
            child: Card(
              color: Colors.white,
              elevation: 3,
              shape: RoundedRectangleBorder(
                borderRadius: BorderRadius.circular(18),
                side: const BorderSide(color: Color(0xFFFED7AA), width: 1.5),
              ),
              child: Padding(
                padding: const EdgeInsets.all(22),
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Image.asset(
                      'assets/crosopide_logo.jpg',
                      width: 190,
                      fit: BoxFit.contain,
                      errorBuilder: (_, _, _) => const Icon(Icons.shield_rounded, size: 56, color: Color(0xFFEA580C)),
                    ),
                    const SizedBox(height: 10),
                    const Text(
                      'Crosop Detective • Chairman Login',
                      textAlign: TextAlign.center,
                      style: TextStyle(fontSize: 18, fontWeight: FontWeight.w900, color: Color(0xFF0F172A)),
                    ),
                    const SizedBox(height: 6),
                    Container(
                      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                      decoration: BoxDecoration(
                        color: const Color(0xFFFFF7ED),
                        borderRadius: BorderRadius.circular(20),
                        border: Border.all(color: const Color(0xFFFDBA74)),
                      ),
                      child: const Text(
                        '🔒 ONE-TIME SECURED DEVICE SIGN IN',
                        style: TextStyle(fontSize: 10, fontWeight: FontWeight.w800, color: Color(0xFFC2410C)),
                      ),
                    ),
                    if (_errorMsg != null) ...[
                      const SizedBox(height: 14),
                      Container(
                        width: double.infinity,
                        padding: const EdgeInsets.all(10),
                        decoration: BoxDecoration(
                          color: const Color(0xFFFEE2E2),
                          borderRadius: BorderRadius.circular(8),
                          border: Border.all(color: const Color(0xFFFECACA)),
                        ),
                        child: Text(_errorMsg!, style: const TextStyle(color: Color(0xFF991B1B), fontSize: 12, fontWeight: FontWeight.w700)),
                      ),
                    ],
                    const SizedBox(height: 16),
                    TextField(
                      controller: _userCtrl,
                      textInputAction: TextInputAction.next,
                      decoration: const InputDecoration(
                        labelText: 'Chairman / Admin Username',
                        prefixIcon: Icon(Icons.person_outline),
                        border: OutlineInputBorder(),
                      ),
                    ),
                    const SizedBox(height: 12),
                    TextField(
                      controller: _passCtrl,
                      obscureText: _obscure,
                      onSubmitted: (_) => _submit(),
                      decoration: InputDecoration(
                        labelText: 'Password',
                        prefixIcon: const Icon(Icons.lock_outline),
                        suffixIcon: IconButton(
                          icon: Icon(_obscure ? Icons.visibility_off : Icons.visibility),
                          onPressed: () => setState(() => _obscure = !_obscure),
                        ),
                        border: const OutlineInputBorder(),
                      ),
                    ),
                    Align(
                      alignment: Alignment.centerRight,
                      child: TextButton.icon(
                        onPressed: () => setState(() => _showServerCfg = !_showServerCfg),
                        icon: const Icon(Icons.settings_ethernet, size: 16, color: Color(0xFFC2410C)),
                        label: Text(
                          _showServerCfg ? 'Hide Server IP' : 'Server: ${_ipCtrl.text}:${_portCtrl.text}',
                          style: const TextStyle(fontSize: 11.5, fontWeight: FontWeight.w700, color: Color(0xFFC2410C)),
                        ),
                      ),
                    ),
                    if (_showServerCfg) ...[
                      Row(
                        children: [
                          Expanded(
                            flex: 2,
                            child: TextField(
                              controller: _ipCtrl,
                              decoration: const InputDecoration(labelText: 'Server IP', border: OutlineInputBorder()),
                            ),
                          ),
                          const SizedBox(width: 8),
                          Expanded(
                            child: TextField(
                              controller: _portCtrl,
                              keyboardType: TextInputType.number,
                              decoration: const InputDecoration(labelText: 'Port', border: OutlineInputBorder()),
                            ),
                          ),
                        ],
                      ),
                      const SizedBox(height: 12),
                    ],
                    SizedBox(
                      width: double.infinity,
                      height: 46,
                      child: ElevatedButton(
                        style: ElevatedButton.styleFrom(
                          backgroundColor: const Color(0xFFEA580C),
                          foregroundColor: Colors.white,
                          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(10)),
                        ),
                        onPressed: _loading ? null : _submit,
                        child: _loading
                            ? const SizedBox(width: 20, height: 20, child: CircularProgressIndicator(color: Colors.white, strokeWidth: 2))
                            : const Text('Sign In to Chairman Portal ➔', style: TextStyle(fontWeight: FontWeight.w800, fontSize: 14)),
                      ),
                    ),
                  ],
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }
}

class MainNavigationScreen extends StatefulWidget {
  final String serverIp;
  final int serverPort;
  final double fontScale;
  final Function(double) onFontScaleChanged;
  final Function(String, int) onServerConfigChanged;
  final Future<void> Function() onLogout;

  const MainNavigationScreen({
    super.key,
    required this.serverIp,
    required this.serverPort,
    required this.fontScale,
    required this.onFontScaleChanged,
    required this.onServerConfigChanged,
    required this.onLogout,
  });

  @override
  State<MainNavigationScreen> createState() => _MainNavigationScreenState();
}

class _MainNavigationScreenState extends State<MainNavigationScreen> {
  int _currentIndex = 0;
  String _keeperPhone = '';
  String _keeperName = '';
  String _collegeName = 'All Institutes (Consolidated)';
  String _selectedInstitutionId = 'all';
  List<dynamic> _institutions = [];

  // Auto-update state
  String _installedVersion = kFallbackAppVersion;
  int _installedBuildCode = kFallbackBuildCode;
  Map<String, dynamic>? _serverVersionInfo;
  bool _updatePopupShown = false;

  String get baseUrl => 'http://${widget.serverIp}:${widget.serverPort}';

  @override
  void initState() {
    super.initState();
    _fetchStatus();
    _initAndCheckUpdates();
  }

  Future<void> _initAndCheckUpdates() async {
    try {
      final info = await _updaterChannel.invokeMapMethod<String, dynamic>('getAppVersionInfo');
      if (info != null && mounted) {
        setState(() {
          _installedVersion = (info['versionName'] ?? kFallbackAppVersion).toString();
          _installedBuildCode = (info['versionCode'] as num?)?.toInt() ?? kFallbackBuildCode;
        });
      }
    } catch (_) {
      // Non-Android / unit test fallback
    }
    await _checkAppUpdate(autoPopup: true);
  }

  Future<Map<String, dynamic>?> _checkAppUpdate({bool autoPopup = false}) async {
    try {
      final uri = Uri.parse('$baseUrl/api/app/version?installed_build_code=$_installedBuildCode');
      final res = await http.get(uri).timeout(const Duration(seconds: 4));
      if (res.statusCode == 200 && mounted) {
        final data = json.decode(res.body) as Map<String, dynamic>;
        setState(() => _serverVersionInfo = data);
        final hasUpdate = data['update_available'] == true ||
            (((data['build_code'] as num?)?.toInt() ?? 0) > _installedBuildCode);
        if (hasUpdate && autoPopup && !_updatePopupShown && mounted) {
          _updatePopupShown = true;
          WidgetsBinding.instance.addPostFrameCallback((_) {
            if (mounted) _showUpdateDialog(data);
          });
        }
        return data;
      }
    } catch (_) {}
    return null;
  }

  void _showUpdateDialog(Map<String, dynamic> versionData) {
    final latestVer = versionData['latest_version'] ?? _installedVersion;
    final sizeMb = versionData['apk_size_mb'] ?? '';
    final notes = versionData['release_notes'] ?? 'New modification / update available.';
    final dlPath = versionData['download_url'] ?? '/download/crosop-detective.apk';
    final fullUrl = dlPath.toString().startsWith('http') ? dlPath.toString() : '$baseUrl$dlPath';

    showDialog(
      context: context,
      barrierDismissible: false,
      builder: (ctx) => _InAppUpdateDialog(
        installedVersion: _installedVersion,
        latestVersion: latestVer.toString(),
        sizeMb: sizeMb.toString(),
        releaseNotes: notes.toString(),
        downloadUrl: fullUrl,
      ),
    );
  }

  Future<void> _fetchStatus() async {
    try {
      final instParam = _selectedInstitutionId != 'all' ? '?institution_id=$_selectedInstitutionId' : '';
      final res = await ChairmanSession.get(Uri.parse('$baseUrl/api/status$instParam'), timeout: const Duration(seconds: 4));
      if (res.statusCode == 200 && mounted) {
        final data = json.decode(res.body);
        setState(() {
          _keeperPhone = (data['store_keeper_phone'] ?? '').toString();
          _keeperName = (data['store_keeper_name'] ?? '').toString();
          _collegeName = data['college_name'] ?? _collegeName;
        });
      }
      final instRes = await ChairmanSession.get(Uri.parse('$baseUrl/api/institutions'), timeout: const Duration(seconds: 4));
      if (instRes.statusCode == 200 && mounted) {
        final instData = json.decode(instRes.body);
        final list = (instData['institutions'] as List?) ?? [];
        _syncInstitutionsList(list);
      }
    } catch (_) {}
  }

  void _syncInstitutionsList(List<dynamic> list) {
    if (!mounted) return;
    final newSig = list.map((e) => '${e['id']}:${e['code']}:${e['name']}').join('|');
    final oldSig = _institutions.map((e) => '${e['id']}:${e['code']}:${e['name']}').join('|');
    if (newSig != oldSig) {
      setState(() {
        _institutions = list;
        final validIds = list.map((e) => e['id'].toString()).toSet();
        if (_selectedInstitutionId != 'all' && !validIds.contains(_selectedInstitutionId)) {
          _selectedInstitutionId = 'all';
        }
      });
    }
  }

  void _syncKeeperFromDashboard(String? name, String? phone) {
    if (!mounted) return;
    final n = (name ?? '').trim();
    final p = (phone ?? '').trim();
    if (n != _keeperName || p != _keeperPhone) {
      setState(() {
        _keeperName = n;
        _keeperPhone = p;
      });
    }
  }

  void _onInstitutionChanged(String newId) {
    if (_selectedInstitutionId == newId) return;
    setState(() {
      _selectedInstitutionId = newId;
      if (newId == 'all') {
        _keeperName = '';
        _keeperPhone = '';
      }
    });
    _fetchStatus();
  }

  Future<void> _callStoreKeeper() async {
    if (_keeperPhone.trim().isEmpty) return;
    final uri = Uri.parse('tel:$_keeperPhone');
    if (await canLaunchUrl(uri)) {
      await launchUrl(uri);
    }
  }

  @override
  Widget build(BuildContext context) {
    final showTopPhone = _selectedInstitutionId != 'all' && _keeperPhone.trim().isNotEmpty;
    final screens = [
      DashboardTab(
        baseUrl: baseUrl,
        keeperPhone: _keeperPhone,
        keeperName: _keeperName,
        selectedInstitutionId: _selectedInstitutionId,
        onInstitutionChanged: _onInstitutionChanged,
        onInstitutionsLoaded: _syncInstitutionsList,
        onKeeperLoaded: _syncKeeperFromDashboard,
        onCall: _callStoreKeeper,
      ),
      StaffHistoryTab(baseUrl: baseUrl, selectedInstitutionId: _selectedInstitutionId),
      CashUpiTab(baseUrl: baseUrl, selectedInstitutionId: _selectedInstitutionId),
      StockTab(baseUrl: baseUrl, selectedInstitutionId: _selectedInstitutionId),
      SettingsTab(
        serverIp: widget.serverIp,
        serverPort: widget.serverPort,
        fontScale: widget.fontScale,
        selectedInstitutionId: _selectedInstitutionId,
        keeperPhone: _keeperPhone,
        keeperName: _keeperName,
        installedVersion: _installedVersion,
        installedBuildCode: _installedBuildCode,
        serverVersionInfo: _serverVersionInfo,
        onCheckUpdate: () => _checkAppUpdate(autoPopup: true),
        onStartUpdate: () {
          if (_serverVersionInfo != null) {
            _showUpdateDialog(_serverVersionInfo!);
          } else {
            _checkAppUpdate(autoPopup: true);
          }
        },
        onFontScaleChanged: widget.onFontScaleChanged,
        onServerConfigChanged: widget.onServerConfigChanged,
        onCall: _callStoreKeeper,
        onLogout: widget.onLogout,
      ),
    ];

    return Scaffold(
      appBar: AppBar(
        title: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const Text(
              'CROSOP DETECTIVE',
              style: TextStyle(fontWeight: FontWeight.bold, fontSize: 16),
            ),
            Text(
              _collegeName,
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
              style: const TextStyle(fontSize: 11, color: Color(0xFFFFEDD5)),
            ),
          ],
        ),
        actions: [
          if (showTopPhone)
            IconButton(
              icon: const Icon(Icons.phone, color: Color(0xFF4ADE80)),
              tooltip: 'Call $_keeperName ($_keeperPhone)',
              onPressed: _callStoreKeeper,
            ),
          IconButton(
            icon: const Icon(Icons.refresh),
            tooltip: 'Refresh',
            onPressed: () {
              setState(() {});
              _fetchStatus();
            },
          ),
        ],
        bottom: PreferredSize(
          preferredSize: const Size.fromHeight(52),
          child: Container(
            margin: const EdgeInsets.fromLTRB(12, 0, 12, 8),
            padding: const EdgeInsets.symmetric(horizontal: 12),
            decoration: BoxDecoration(
              color: Colors.white,
              borderRadius: BorderRadius.circular(10),
              boxShadow: [BoxShadow(color: Colors.black.withValues(alpha: 0.12), blurRadius: 4, offset: const Offset(0, 2))],
            ),
            child: DropdownButtonHideUnderline(
              child: DropdownButton<String>(
                value: _selectedInstitutionId,
                isExpanded: true,
                dropdownColor: Colors.white,
                iconEnabledColor: const Color(0xFFC2410C),
                style: const TextStyle(color: Color(0xFFC2410C), fontWeight: FontWeight.w800, fontSize: 13),
                items: [
                  const DropdownMenuItem<String>(
                    value: 'all',
                    child: Text('🌐 All Institutes (Total Consolidated)', overflow: TextOverflow.ellipsis),
                  ),
                  ..._institutions.map((inst) {
                    return DropdownMenuItem<String>(
                      value: inst['id'].toString(),
                      child: Text('🏛️ ${inst['code']} • ${inst['name']}', overflow: TextOverflow.ellipsis),
                    );
                  }),
                ],
                onChanged: (val) {
                  if (val != null) _onInstitutionChanged(val);
                },
              ),
            ),
          ),
        ),
      ),
      body: screens[_currentIndex],
      bottomNavigationBar: NavigationBar(
        selectedIndex: _currentIndex,
        onDestinationSelected: (idx) => setState(() => _currentIndex = idx),
        destinations: const [
          NavigationDestination(icon: Icon(Icons.dashboard_outlined), selectedIcon: Icon(Icons.dashboard), label: 'Overview'),
          NavigationDestination(icon: Icon(Icons.assignment_ind_outlined), selectedIcon: Icon(Icons.assignment_ind), label: 'Staff Hist'),
          NavigationDestination(icon: Icon(Icons.account_balance_wallet_outlined), selectedIcon: Icon(Icons.account_balance_wallet), label: 'Cash/UPI'),
          NavigationDestination(icon: Icon(Icons.inventory_2_outlined), selectedIcon: Icon(Icons.inventory_2), label: 'Stock'),
          NavigationDestination(icon: Icon(Icons.settings_outlined), selectedIcon: Icon(Icons.settings), label: 'Settings'),
        ],
      ),
    );
  }
}

// ---------------- DASHBOARD TAB (UNIFIED EXECUTIVE OVERVIEW) ----------------
class DashboardTab extends StatefulWidget {
  final String baseUrl;
  final String keeperPhone;
  final String keeperName;
  final String selectedInstitutionId;
  final Function(String) onInstitutionChanged;
  final Function(List<dynamic>)? onInstitutionsLoaded;
  final Function(String?, String?)? onKeeperLoaded;
  final VoidCallback onCall;

  const DashboardTab({
    super.key,
    required this.baseUrl,
    required this.keeperPhone,
    required this.keeperName,
    required this.selectedInstitutionId,
    required this.onInstitutionChanged,
    this.onInstitutionsLoaded,
    this.onKeeperLoaded,
    required this.onCall,
  });

  @override
  State<DashboardTab> createState() => _DashboardTabState();
}

class _DashboardTabState extends State<DashboardTab> {
  Map<String, dynamic>? _data;
  bool _loading = true;
  String? _error;

  String get _selectedInstitutionId => widget.selectedInstitutionId;
  Map<String, dynamic>? _lossIntelligence;
  Map<String, dynamic>? _profitAnalytics;

  // Staff Usage Tracker State
  Map<String, dynamic>? _staffUsage;
  bool _staffLoading = false;
  late DateTime _staffStart;
  late DateTime _staffEnd;
  String _activePreset = 'month';
  String _staffSortBy = 'value_desc';
  String _staffDept = '';
  final TextEditingController _staffSearchCtrl = TextEditingController();
  String _feedFilter = 'ALL'; // ALL, PAID, STAFF, COPY
  Timer? _autoSyncTimer;

  @override
  void initState() {
    super.initState();
    final now = DateTime.now();
    _staffStart = DateTime(now.year, now.month, 1);
    _staffEnd = now;
    _load();
    _loadStaffUsage();

    // Auto update every 1 second without user knowing it (silent background refresh)
    _autoSyncTimer = Timer.periodic(const Duration(seconds: 1), (_) {
      if (mounted) {
        _silentBackgroundUpdate();
      }
    });
  }

  @override
  void didUpdateWidget(covariant DashboardTab oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.selectedInstitutionId != widget.selectedInstitutionId) {
      _load();
      _loadStaffUsage();
    }
  }

  @override
  void dispose() {
    _autoSyncTimer?.cancel();
    _staffSearchCtrl.dispose();
    super.dispose();
  }

  Future<void> _silentBackgroundUpdate() async {
    try {
      final instParam = _selectedInstitutionId != 'all' ? '?institution_id=$_selectedInstitutionId' : '';
      final res = await ChairmanSession.get(Uri.parse('${widget.baseUrl}/api/dashboard$instParam'), timeout: const Duration(seconds: 2));
      if (res.statusCode == 200 && mounted) {
        final parsed = json.decode(res.body);
        setState(() {
          _data = parsed;
          _error = null;
        });
        if (parsed['institutions'] is List && widget.onInstitutionsLoaded != null) {
          widget.onInstitutionsLoaded!(parsed['institutions'] as List);
        }
        if (widget.onKeeperLoaded != null) {
          widget.onKeeperLoaded!(parsed['store_keeper_name']?.toString(), parsed['store_keeper_phone']?.toString());
        }
      }
    } catch (_) {
      // Background auto-refresh fails silently so user is never interrupted
    }
  }

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final instParam = _selectedInstitutionId != 'all' ? '?institution_id=$_selectedInstitutionId' : '';
      final res = await ChairmanSession.get(Uri.parse('${widget.baseUrl}/api/dashboard$instParam'), timeout: const Duration(seconds: 5));
      if (res.statusCode == 200) {
        final parsed = json.decode(res.body);
        setState(() {
          _data = parsed;
          _loading = false;
        });
        if (parsed['institutions'] is List && widget.onInstitutionsLoaded != null) {
          widget.onInstitutionsLoaded!(parsed['institutions'] as List);
        }
        if (widget.onKeeperLoaded != null) {
          widget.onKeeperLoaded!(parsed['store_keeper_name']?.toString(), parsed['store_keeper_phone']?.toString());
        }
        _loadLossIntelligence();
        _loadProfitAnalytics();
      } else {
        setState(() {
          _error = 'Server returned error: ${res.statusCode}';
          _loading = false;
        });
      }
    } catch (e) {
      setState(() {
        _error = 'Could not connect to store server at ${widget.baseUrl}. Check Wi-Fi connection.';
        _loading = false;
      });
    }
  }

  Future<void> _loadLossIntelligence() async {
    try {
      final instParam = _selectedInstitutionId != 'all' ? '?institution_id=$_selectedInstitutionId' : '';
      final uri = Uri.parse('${widget.baseUrl}/api/audit/loss-intelligence$instParam');
      final res = await ChairmanSession.get(uri, timeout: const Duration(seconds: 4));
      if (res.statusCode == 200 && mounted) {
        setState(() => _lossIntelligence = json.decode(res.body));
      }
    } catch (_) {}
  }

  Future<void> _loadProfitAnalytics() async {
    try {
      final instParam = _selectedInstitutionId != 'all' ? '&institution_id=$_selectedInstitutionId' : '';
      final fmt = DateFormat('yyyy-MM-dd');
      final sStr = fmt.format(_staffStart);
      final eStr = fmt.format(_staffEnd);
      final uri = Uri.parse('${widget.baseUrl}/api/financial/profit?start_date=$sStr&end_date=$eStr$instParam');
      final res = await ChairmanSession.get(uri, timeout: const Duration(seconds: 4));
      if (res.statusCode == 200 && mounted) {
        setState(() => _profitAnalytics = json.decode(res.body));
      }
    } catch (_) {}
  }

  Future<void> _loadStaffUsage() async {
    setState(() => _staffLoading = true);
    try {
      final fmt = DateFormat('yyyy-MM-dd');
      final sStr = fmt.format(_staffStart);
      final eStr = fmt.format(_staffEnd);
      final q = _staffSearchCtrl.text.trim();
      final instParam = _selectedInstitutionId != 'all' ? '&institution_id=$_selectedInstitutionId' : '';
      final deptParam = _staffDept.isNotEmpty ? '&department=${Uri.encodeComponent(_staffDept)}' : '';
      final uri = Uri.parse(
        '${widget.baseUrl}/api/staff-usage?start_date=$sStr&end_date=$eStr&search=${Uri.encodeComponent(q)}&sort_by=$_staffSortBy$deptParam$instParam',
      );
      final res = await ChairmanSession.get(uri, timeout: const Duration(seconds: 5));
      if (res.statusCode == 200) {
        setState(() {
          _staffUsage = json.decode(res.body);
          _staffLoading = false;
        });
      } else {
        setState(() => _staffLoading = false);
      }
    } catch (_) {
      setState(() => _staffLoading = false);
    }
  }

  void _setPreset(String preset) {
    final now = DateTime.now();
    setState(() {
      _activePreset = preset;
      if (preset == 'today') {
        _staffStart = now;
        _staffEnd = now;
      } else if (preset == '7days') {
        _staffStart = now.subtract(const Duration(days: 7));
        _staffEnd = now;
      } else if (preset == 'month') {
        _staffStart = DateTime(now.year, now.month, 1);
        _staffEnd = now;
      } else if (preset == 'all') {
        _staffStart = DateTime(2025, 1, 1);
        _staffEnd = DateTime(2030, 12, 31);
      }
    });
    _loadStaffUsage();
    _loadProfitAnalytics();
  }

  Future<void> _pickStartDate() async {
    final picked = await showDatePicker(
      context: context,
      initialDate: _staffStart,
      firstDate: DateTime(2025),
      lastDate: DateTime(2030),
    );
    if (picked != null) {
      setState(() {
        _staffStart = picked;
        _activePreset = 'custom';
      });
      _loadStaffUsage();
      _loadProfitAnalytics();
    }
  }

  Future<void> _pickEndDate() async {
    final picked = await showDatePicker(
      context: context,
      initialDate: _staffEnd,
      firstDate: DateTime(2025),
      lastDate: DateTime(2030),
    );
    if (picked != null) {
      setState(() {
        _staffEnd = picked;
        _activePreset = 'custom';
      });
      _loadStaffUsage();
      _loadProfitAnalytics();
    }
  }

  @override
  Widget build(BuildContext context) {
    if (_loading) {
      return const Center(child: CircularProgressIndicator());
    }

    if (_error != null) {
      return Center(
        child: Padding(
          padding: const EdgeInsets.all(20.0),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              const Icon(Icons.wifi_off, size: 60, color: Colors.red),
              const SizedBox(height: 12),
              Text(_error!, textAlign: TextAlign.center, style: const TextStyle(fontWeight: FontWeight.bold)),
              const SizedBox(height: 16),
              ElevatedButton.icon(
                onPressed: () {
                  _load();
                  _loadStaffUsage();
                },
                icon: const Icon(Icons.refresh),
                label: const Text('Try Again'),
              )
            ],
          ),
        ),
      );
    }

    final d = _data!;
    final fmt = DateFormat('dd MMM yyyy');

    // Filter live transactions
    final allSales = (d['recent_sales'] as List?) ?? [];
    final filteredSales = allSales.where((s) {
      if (_feedFilter == 'PAID') {
        return s['sale_type'] == 'ITEM_SALE' && s['payment_mode'] != 'Free_Staff_College';
      } else if (_feedFilter == 'STAFF') {
        return s['sale_type'] == 'STAFF_COLLEGE_ISSUE' || s['payment_mode'] == 'Free_Staff_College';
      } else if (_feedFilter == 'COPY') {
        return s['sale_type'] == 'COPY_PAID' || s['sale_type'] == 'COPY_OFFICIAL';
      }
      return true;
    }).toList();

    return RefreshIndicator(
      onRefresh: () async {
        await _load();
        await _loadStaffUsage();
      },
      child: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          // 1-Tap Call Assigned Store Keeper Card (ONLY shown when an individual institute is selected)
          if (_selectedInstitutionId != 'all') ...[
            Card(
              color: Colors.white,
              elevation: 3,
              shape: RoundedRectangleBorder(
                borderRadius: BorderRadius.circular(12),
                side: const BorderSide(color: Color(0xFF9A3412), width: 2),
              ),
              child: Padding(
                padding: const EdgeInsets.all(16),
                child: Column(
                  children: [
                    Text(
                      'Assigned Store Keeper: ${widget.keeperName.isNotEmpty ? widget.keeperName : 'Store Keeper'}',
                      style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 16, color: Color(0xFFC2410C)),
                    ),
                    const SizedBox(height: 8),
                    if (widget.keeperPhone.trim().isNotEmpty)
                      ElevatedButton.icon(
                        style: ElevatedButton.styleFrom(
                          backgroundColor: const Color(0xFF16A34A),
                          foregroundColor: Colors.white,
                          minimumSize: const Size.fromHeight(48),
                          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(8)),
                        ),
                        icon: const Icon(Icons.call, size: 24),
                        label: Text(
                          '📞 Call Store Keeper (${widget.keeperPhone})',
                          style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 15),
                        ),
                        onPressed: widget.onCall,
                      )
                    else
                      const Text(
                        'No phone number assigned for this institute\'s store keeper.',
                        style: TextStyle(fontSize: 12, color: Color(0xFF64748B), fontWeight: FontWeight.w600),
                      ),
                  ],
                ),
              ),
            ),
            const SizedBox(height: 14),
          ],

          // Out of Stock & Low Stock Alerts
          if ((d['out_of_stock_count'] ?? 0) > 0)
            InkWell(
              borderRadius: BorderRadius.circular(8),
              onTap: () {
                Navigator.of(context).push(
                  MaterialPageRoute(
                    builder: (context) => StockItemsDetailPage(
                      baseUrl: widget.baseUrl,
                      title: 'Out of Stock Items',
                      filter: 'OUT',
                      isDanger: true,
                      selectedInstitutionId: _selectedInstitutionId,
                    ),
                  ),
                );
              },
              child: Container(
                margin: const EdgeInsets.only(bottom: 10),
                padding: const EdgeInsets.all(12),
                decoration: BoxDecoration(
                  color: const Color(0xFFFEE2E2),
                  border: Border.all(color: const Color(0xFFB91C1C), width: 1.5),
                  borderRadius: BorderRadius.circular(8),
                ),
                child: Row(
                  children: [
                    const Icon(Icons.error, color: Color(0xFFB91C1C), size: 26),
                    const SizedBox(width: 10),
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            'CRITICAL: ${d['out_of_stock_count']} Items OUT OF STOCK',
                            style: const TextStyle(color: Color(0xFFB91C1C), fontWeight: FontWeight.bold, fontSize: 13),
                          ),
                          const SizedBox(height: 2),
                          const Text(
                            'Tap to see which items need restocking ➔',
                            style: TextStyle(color: Color(0xFF7F1D1D), fontSize: 11, fontWeight: FontWeight.w600),
                          ),
                        ],
                      ),
                    ),
                    const Icon(Icons.arrow_forward_ios, color: Color(0xFFB91C1C), size: 14),
                  ],
                ),
              ),
            ),

          if ((d['low_stock_count'] ?? 0) > 0)
            InkWell(
              borderRadius: BorderRadius.circular(8),
              onTap: () {
                Navigator.of(context).push(
                  MaterialPageRoute(
                    builder: (context) => StockItemsDetailPage(
                      baseUrl: widget.baseUrl,
                      title: 'Low Stock Alert Items',
                      filter: 'LOW',
                      isDanger: false,
                      selectedInstitutionId: _selectedInstitutionId,
                    ),
                  ),
                );
              },
              child: Container(
                margin: const EdgeInsets.only(bottom: 10),
                padding: const EdgeInsets.all(12),
                decoration: BoxDecoration(
                  color: const Color(0xFFFEF3C7),
                  border: Border.all(color: const Color(0xFFB45309), width: 1.5),
                  borderRadius: BorderRadius.circular(8),
                ),
                child: Row(
                  children: [
                    const Icon(Icons.warning, color: Color(0xFFB45309), size: 26),
                    const SizedBox(width: 10),
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            'WARNING: ${d['low_stock_count']} Items LOW in Stock',
                            style: const TextStyle(color: Color(0xFFB45309), fontWeight: FontWeight.bold, fontSize: 13),
                          ),
                          const SizedBox(height: 2),
                          const Text(
                            'Tap to view items below alert threshold ➔',
                            style: TextStyle(color: Color(0xFF78350F), fontSize: 11, fontWeight: FontWeight.w600),
                          ),
                        ],
                      ),
                    ),
                    const Icon(Icons.arrow_forward_ios, color: Color(0xFFB45309), size: 14),
                  ],
                ),
              ),
            ),

          // Primary KPI Grid (Sales + Net Profit + Transactions + Staff Free + Paper)
          Row(
            children: [
              Expanded(
                child: _buildMetricCard(
                  'Today Sales',
                  '₹${d['today_revenue']}',
                  '${d['today_transactions']} Transactions',
                  const Color(0xFFC2410C),
                ),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: _buildMetricCard(
                  'Today Net Profit',
                  '₹${d['today_profit'] ?? 0}',
                  'COGS & Paper: ₹${d['today_cost'] ?? 0}',
                  const Color(0xFF059669),
                ),
              ),
            ],
          ),
          const SizedBox(height: 12),

          Row(
            children: [
              Expanded(
                child: _buildMetricCard(
                  'Staff Free Supplies',
                  '₹${d['today_staff_issues_value'] ?? 0}',
                  '${d['today_staff_issues_count'] ?? 0} Requisitions Today',
                  const Color(0xFFEA580C),
                ),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: _buildMetricCard(
                  'Paper Consumed',
                  '${d['total_paper_sheets_today']} Sheets',
                  'Paid: ${d['copies_paid_count']} | Free: ${d['copies_official_count']}',
                  const Color(0xFFEA580C),
                ),
              ),
            ],
          ),
          const SizedBox(height: 14),

          // Institute-Wise Sales & Profit Breakdown (when viewing All Institutes Total)
          if (_selectedInstitutionId == 'all' && ((d['institute_breakdown'] as List?) ?? []).isNotEmpty)
            Card(
              color: Colors.white,
              elevation: 3,
              shape: RoundedRectangleBorder(
                borderRadius: BorderRadius.circular(12),
                side: const BorderSide(color: Color(0xFF93C5FD), width: 1.5),
              ),
              child: Padding(
                padding: const EdgeInsets.all(14),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                      children: [
                        const Expanded(
                          child: Text(
                            '🏢 Institute-Wise Sales & Profit',
                            style: TextStyle(fontWeight: FontWeight.w900, fontSize: 15, color: Color(0xFFC2410C)),
                          ),
                        ),
                        Container(
                          padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                          decoration: BoxDecoration(color: const Color(0xFFDBEAFE), borderRadius: BorderRadius.circular(12)),
                          child: const Text('TAP TO INSPECT', style: TextStyle(fontSize: 9.5, fontWeight: FontWeight.w900, color: Color(0xFF9A3412))),
                        ),
                      ],
                    ),
                    const SizedBox(height: 4),
                    const Text(
                      'Today\'s sales & net profit per institute (select any to filter)',
                      style: TextStyle(fontSize: 11, color: Color(0xFF64748B), fontWeight: FontWeight.w600),
                    ),
                    const SizedBox(height: 10),
                    ...((d['institute_breakdown'] as List).map((inst) {
                      return InkWell(
                        borderRadius: BorderRadius.circular(8),
                        onTap: () => widget.onInstitutionChanged(inst['institution_id'].toString()),
                        child: Container(
                          margin: const EdgeInsets.only(bottom: 8),
                          padding: const EdgeInsets.all(10),
                          decoration: BoxDecoration(
                            color: const Color(0xFFF8FAFC),
                            borderRadius: BorderRadius.circular(8),
                            border: Border.all(color: const Color(0xFFCBD5E1)),
                          ),
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Row(
                                mainAxisAlignment: MainAxisAlignment.spaceBetween,
                                children: [
                                  Expanded(
                                    child: Text(
                                      '${inst['code']} • ${inst['name']}',
                                      style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 12.5, color: Color(0xFF0F172A)),
                                      overflow: TextOverflow.ellipsis,
                                    ),
                                  ),
                                  Text(
                                    'Margin ${inst['margin_pct'] ?? 0}%',
                                    style: const TextStyle(fontSize: 10.5, fontWeight: FontWeight.w800, color: Color(0xFF15803D)),
                                  ),
                                ],
                              ),
                              const SizedBox(height: 4),
                              Row(
                                mainAxisAlignment: MainAxisAlignment.spaceBetween,
                                children: [
                                  Text('Sales: ₹${inst['revenue']}', style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 12, color: Color(0xFFC2410C))),
                                  Text('Profit: ₹${inst['profit']}', style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 12, color: Color(0xFF059669))),
                                  Text('${inst['transactions']} txns ➔', style: const TextStyle(fontSize: 11, color: Color(0xFF64748B), fontWeight: FontWeight.w600)),
                                ],
                              ),
                              const SizedBox(height: 4),
                              Row(
                                mainAxisAlignment: MainAxisAlignment.spaceBetween,
                                children: [
                                  Text(
                                    '👤 Keeper: ${inst['store_keeper_name'] ?? 'Store Keeper'}',
                                    style: const TextStyle(fontSize: 10.5, color: Color(0xFF475569), fontWeight: FontWeight.w600),
                                  ),
                                  Text(
                                    ((inst['store_keeper_phone'] ?? '').toString().trim().isNotEmpty)
                                        ? '📞 ${inst['store_keeper_phone']}'
                                        : 'No phone',
                                    style: TextStyle(
                                      fontSize: 10.5,
                                      fontWeight: FontWeight.w700,
                                      color: ((inst['store_keeper_phone'] ?? '').toString().trim().isNotEmpty)
                                          ? const Color(0xFF16A34A)
                                          : const Color(0xFF94A3B8),
                                    ),
                                  ),
                                ],
                              ),
                            ],
                          ),
                        ),
                      );
                    })),
                    Container(
                      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
                      decoration: BoxDecoration(
                        color: const Color(0xFFC2410C),
                        borderRadius: BorderRadius.circular(8),
                      ),
                      child: Row(
                        mainAxisAlignment: MainAxisAlignment.spaceBetween,
                        children: [
                          Text(
                            'TOTAL (${(d['institute_breakdown'] as List).length} Institutes)',
                            style: const TextStyle(color: Colors.white, fontWeight: FontWeight.w900, fontSize: 12),
                          ),
                          Text(
                            'Sales: ₹${d['today_revenue']} • Profit: ₹${d['today_profit'] ?? 0}',
                            style: const TextStyle(color: Color(0xFF86EFAC), fontWeight: FontWeight.w900, fontSize: 12),
                          ),
                        ],
                      ),
                    ),
                  ],
                ),
              ),
            ),

          if (_lossIntelligence != null && _lossIntelligence!['success'] == true) ...[
            Card(
              color: const Color(0xFFFAFAFA),
              elevation: 2,
              shape: RoundedRectangleBorder(
                borderRadius: BorderRadius.circular(12),
                side: const BorderSide(color: Color(0xFFE2E8F0), width: 1.5),
              ),
              child: Padding(
                padding: const EdgeInsets.all(14),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                      children: [
                        const Expanded(
                          child: Text(
                            '🧠 Loss & Discrepancy IQ Audit',
                            style: TextStyle(fontWeight: FontWeight.w900, fontSize: 14.5, color: Color(0xFF0F172A)),
                          ),
                        ),
                        Container(
                          padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                          decoration: BoxDecoration(
                            color: ((_lossIntelligence!['iq_risk_score'] ?? 0) as num) > 50
                                ? const Color(0xFFFEE2E2)
                                : (((_lossIntelligence!['iq_risk_score'] ?? 0) as num) > 20 ? const Color(0xFFFEF3C7) : const Color(0xFFD1FAE5)),
                            borderRadius: BorderRadius.circular(12),
                          ),
                          child: Text(
                            '${_lossIntelligence!['iq_status'] ?? 'HEALTHY'}',
                            style: const TextStyle(fontSize: 9.5, fontWeight: FontWeight.w900, color: Color(0xFF065F46)),
                          ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 8),
                    Row(
                      children: [
                        Expanded(
                          child: _buildMiniStat(
                            'Paper Leakage',
                            '${_lossIntelligence!['paper_shrinkage_sheets'] ?? 0} sheets',
                            const Color(0xFFDC2626),
                          ),
                        ),
                        Expanded(
                          child: _buildMiniStat(
                            'Free Supplies',
                            '₹${_lossIntelligence!['free_requisitions_total_value'] ?? 0}',
                            const Color(0xFF4F46E5),
                          ),
                        ),
                        Expanded(
                          child: _buildMiniStat(
                            'Margin Flaws',
                            '${_lossIntelligence!['margin_flaws_count'] ?? 0} items',
                            const Color(0xFFD97706),
                          ),
                        ),
                      ],
                    ),
                  ],
                ),
              ),
            ),
            const SizedBox(height: 12),
          ],

          if (_profitAnalytics != null && _profitAnalytics!['success'] == true) ...[
            const SizedBox(height: 12),
            Card(
              color: const Color(0xFFF0FDF4),
              elevation: 2,
              shape: RoundedRectangleBorder(
                borderRadius: BorderRadius.circular(12),
                side: const BorderSide(color: Color(0xFF86EFAC), width: 1.5),
              ),
              child: Padding(
                padding: const EdgeInsets.all(14),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                      children: [
                        const Expanded(
                          child: Text(
                            '💹 Period Sales & Net Profit',
                            style: TextStyle(fontWeight: FontWeight.w900, fontSize: 15, color: Color(0xFF065F46)),
                          ),
                        ),
                        Container(
                          padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                          decoration: BoxDecoration(color: const Color(0xFFDCFCE7), borderRadius: BorderRadius.circular(12)),
                          child: Text(
                            'Margin: ${_profitAnalytics!['overall_margin_pct'] ?? 0}%',
                            style: const TextStyle(fontSize: 10.5, fontWeight: FontWeight.w900, color: Color(0xFF15803D)),
                          ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 4),
                    Text(
                      'Range: ${fmt.format(_staffStart)} to ${fmt.format(_staffEnd)}',
                      style: const TextStyle(fontSize: 11, color: Color(0xFF047857), fontWeight: FontWeight.w600),
                    ),
                    const SizedBox(height: 10),
                    Row(
                      children: [
                        Expanded(child: _buildMiniStat('Period Sales', '₹${_profitAnalytics!['total_revenue'] ?? 0}', const Color(0xFFC2410C))),
                        Expanded(child: _buildMiniStat('Net Profit', '₹${_profitAnalytics!['total_net_profit'] ?? 0}', const Color(0xFF059669))),
                        Expanded(child: _buildMiniStat('COGS & Paper', '₹${_profitAnalytics!['total_cogs'] ?? 0}', const Color(0xFFB91C1C))),
                      ],
                    ),
                  ],
                ),
              ),
            ),
          ],
          const SizedBox(height: 16),

          // ================= STAFF INSTITUTIONAL STORE USAGE TRACKER =================
          Card(
            color: Colors.white,
            elevation: 3,
            shape: RoundedRectangleBorder(
              borderRadius: BorderRadius.circular(12),
              side: const BorderSide(color: Color(0xFF818CF8), width: 1.5),
            ),
            child: Padding(
              padding: const EdgeInsets.all(14),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      const Expanded(
                        child: Text(
                          '🏛️ Staff Institutional Store Usage',
                          style: TextStyle(fontWeight: FontWeight.w900, fontSize: 15, color: Color(0xFF1E1B4B)),
                        ),
                      ),
                      if (_staffLoading)
                        const SizedBox(width: 16, height: 16, child: CircularProgressIndicator(strokeWidth: 2))
                      else
                        IconButton(
                          icon: const Icon(Icons.refresh, size: 20, color: Color(0xFF4338CA)),
                          onPressed: _loadStaffUsage,
                          padding: EdgeInsets.zero,
                          constraints: const BoxConstraints(),
                        ),
                    ],
                  ),
                  const Text(
                    'Track supplies and photocopies issued to staff across custom dates',
                    style: TextStyle(fontSize: 11, color: Color(0xFF64748B), fontWeight: FontWeight.w600),
                  ),
                  const SizedBox(height: 10),

                  // Search Field
                  TextField(
                    controller: _staffSearchCtrl,
                    decoration: InputDecoration(
                      hintText: 'Search Staff ID, Name, Phone, Dept, or Item...',
                      prefixIcon: const Icon(Icons.search, size: 20),
                      isDense: true,
                      contentPadding: const EdgeInsets.symmetric(vertical: 8, horizontal: 12),
                      border: OutlineInputBorder(borderRadius: BorderRadius.circular(8)),
                    ),
                    onSubmitted: (_) => _loadStaffUsage(),
                  ),
                  const SizedBox(height: 8),

                  // Sort & Department Filter Row
                  Row(
                    children: [
                      Expanded(
                        child: DropdownButtonFormField<String>(
                          initialValue: _staffSortBy,
                          isExpanded: true,
                          decoration: InputDecoration(
                            isDense: true,
                            contentPadding: const EdgeInsets.symmetric(horizontal: 10, vertical: 8),
                            border: OutlineInputBorder(borderRadius: BorderRadius.circular(8)),
                          ),
                          style: const TextStyle(fontSize: 11.5, fontWeight: FontWeight.w700, color: Color(0xFF0F172A)),
                          items: const [
                            DropdownMenuItem(value: 'value_desc', child: Text('Sort: Value (High ➔ Low)', overflow: TextOverflow.ellipsis)),
                            DropdownMenuItem(value: 'name_asc', child: Text('Sort: Name (A-Z)', overflow: TextOverflow.ellipsis)),
                            DropdownMenuItem(value: 'id_asc', child: Text('Sort: Staff ID (A-Z)', overflow: TextOverflow.ellipsis)),
                            DropdownMenuItem(value: 'dept_asc', child: Text('Sort: Department (A-Z)', overflow: TextOverflow.ellipsis)),
                            DropdownMenuItem(value: 'copies_desc', child: Text('Sort: Most Copies', overflow: TextOverflow.ellipsis)),
                            DropdownMenuItem(value: 'visits_desc', child: Text('Sort: Most Visits', overflow: TextOverflow.ellipsis)),
                            DropdownMenuItem(value: 'recent_desc', child: Text('Sort: Latest Activity', overflow: TextOverflow.ellipsis)),
                          ],
                          onChanged: (v) {
                            if (v != null) {
                              setState(() => _staffSortBy = v);
                              _loadStaffUsage();
                            }
                          },
                        ),
                      ),
                      const SizedBox(width: 8),
                      Expanded(
                        child: Builder(
                          builder: (context) {
                            final depts = ((_staffUsage?['departments'] as List?) ?? []).map((e) => e.toString()).toList();
                            final currentDept = depts.contains(_staffDept) ? _staffDept : '';
                            return DropdownButtonFormField<String>(
                              initialValue: currentDept,
                              isExpanded: true,
                              decoration: InputDecoration(
                                isDense: true,
                                contentPadding: const EdgeInsets.symmetric(horizontal: 10, vertical: 8),
                                border: OutlineInputBorder(borderRadius: BorderRadius.circular(8)),
                              ),
                              style: const TextStyle(fontSize: 11.5, fontWeight: FontWeight.w700, color: Color(0xFF0F172A)),
                              items: [
                                const DropdownMenuItem(value: '', child: Text('All Departments', overflow: TextOverflow.ellipsis)),
                                ...depts.map((d) => DropdownMenuItem(value: d, child: Text(d, overflow: TextOverflow.ellipsis))),
                              ],
                              onChanged: (v) {
                                setState(() => _staffDept = v ?? '');
                                _loadStaffUsage();
                              },
                            );
                          },
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 10),

                  // Date range selector buttons
                  Row(
                    children: [
                      Expanded(
                        child: OutlinedButton.icon(
                          icon: const Icon(Icons.calendar_today, size: 14),
                          label: Text(fmt.format(_staffStart), style: const TextStyle(fontSize: 11)),
                          style: OutlinedButton.styleFrom(
                            padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 8),
                            shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(6)),
                          ),
                          onPressed: _pickStartDate,
                        ),
                      ),
                      const Padding(
                        padding: EdgeInsets.symmetric(horizontal: 6.0),
                        child: Text('to', style: TextStyle(fontWeight: FontWeight.bold, fontSize: 12)),
                      ),
                      Expanded(
                        child: OutlinedButton.icon(
                          icon: const Icon(Icons.calendar_today, size: 14),
                          label: Text(fmt.format(_staffEnd), style: const TextStyle(fontSize: 11)),
                          style: OutlinedButton.styleFrom(
                            padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 8),
                            shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(6)),
                          ),
                          onPressed: _pickEndDate,
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 8),

                  // Preset chips
                  SingleChildScrollView(
                    scrollDirection: Axis.horizontal,
                    child: Row(
                      children: [
                        _buildPresetChip('Today', 'today'),
                        const SizedBox(width: 6),
                        _buildPresetChip('7 Days', '7days'),
                        const SizedBox(width: 6),
                        _buildPresetChip('This Month', 'month'),
                        const SizedBox(width: 6),
                        _buildPresetChip('All Time', 'all'),
                      ],
                    ),
                  ),
                  const SizedBox(height: 12),

                  // Summary Badges Grid
                  if (_staffUsage != null) ...[
                    Container(
                      padding: const EdgeInsets.all(10),
                      decoration: BoxDecoration(
                        color: const Color(0xFFF8FAFC),
                        borderRadius: BorderRadius.circular(8),
                        border: Border.all(color: const Color(0xFFE2E8F0)),
                      ),
                      child: Row(
                        children: [
                          Expanded(
                            child: _buildMiniStat(
                              'Beneficiaries',
                              '${_staffUsage!['summary']?['total_staff_count'] ?? 0}',
                              const Color(0xFF1D4ED8),
                            ),
                          ),
                          Expanded(
                            child: _buildMiniStat(
                              'Supplies Value',
                              '₹${_staffUsage!['summary']?['grand_total_items_value'] ?? 0}',
                              const Color(0xFF16A34A),
                            ),
                          ),
                          Expanded(
                            child: _buildMiniStat(
                              'Items Qty',
                              '${_staffUsage!['summary']?['grand_total_items_count'] ?? 0}',
                              const Color(0xFF9333EA),
                            ),
                          ),
                          Expanded(
                            child: _buildMiniStat(
                              'Copies',
                              '${_staffUsage!['summary']?['grand_total_copies_sheets'] ?? 0}',
                              const Color(0xFFD97706),
                            ),
                          ),
                        ],
                      ),
                    ),
                    const SizedBox(height: 12),

                    // Staff List
                    ...(((_staffUsage!['staff_list'] as List?) ?? []).isEmpty
                        ? [
                            const Padding(
                              padding: EdgeInsets.symmetric(vertical: 12),
                              child: Center(
                                child: Text('No staff requisitions in selected dates.', style: TextStyle(color: Color(0xFF94A3B8))),
                              ),
                            )
                          ]
                        : ((_staffUsage!['staff_list'] as List).map((st) {
                            final itemsList = (st['items_breakdown'] as List?) ?? [];
                            final actList = (st['activity'] as List?) ?? [];
                            final phone = (st['staff_phone'] ?? '').toString().trim();
                            return Container(
                              margin: const EdgeInsets.only(bottom: 8),
                              decoration: BoxDecoration(
                                color: Colors.white,
                                borderRadius: BorderRadius.circular(8),
                                border: Border.all(color: const Color(0xFFCBD5E1)),
                              ),
                              child: ExpansionTile(
                                leading: CircleAvatar(
                                  radius: 18,
                                  backgroundColor: const Color(0xFFFFEDD5),
                                  child: Text(
                                    (st['staff_id'] ?? 'STF').toString().length > 3
                                        ? (st['staff_id'] ?? 'STF').toString().substring(0, 3)
                                        : (st['staff_id'] ?? 'STF'),
                                    style: const TextStyle(fontSize: 10, fontWeight: FontWeight.bold, color: Color(0xFFC2410C)),
                                  ),
                                ),
                                title: Text(
                                  '${st['staff_name']} (${st['staff_id']})',
                                  style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 13, color: Color(0xFF0F172A)),
                                ),
                                subtitle: Text(
                                  'Dept: ${st['department']}${phone.isNotEmpty ? ' • 📞 $phone' : ''} • ${st['total_items_count']} items • ${st['total_copies_sheets']} sheets',
                                  style: const TextStyle(fontSize: 11, color: Color(0xFF64748B)),
                                ),
                                trailing: Text(
                                  '₹${st['total_items_value']}',
                                  style: const TextStyle(fontWeight: FontWeight.w900, fontSize: 13, color: Color(0xFF16A34A)),
                                ),
                                children: [
                                  Padding(
                                    padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 8),
                                    child: Column(
                                      crossAxisAlignment: CrossAxisAlignment.start,
                                      children: [
                                        if (phone.isNotEmpty)
                                          Padding(
                                            padding: const EdgeInsets.only(bottom: 6),
                                            child: InkWell(
                                              onTap: () async {
                                                final u = Uri.parse('tel:$phone');
                                                if (await canLaunchUrl(u)) await launchUrl(u);
                                              },
                                              child: Row(
                                                children: [
                                                  const Icon(Icons.phone, size: 14, color: Color(0xFF16A34A)),
                                                  const SizedBox(width: 6),
                                                  Text('Contact: $phone (Tap to call)', style: const TextStyle(fontSize: 11.5, fontWeight: FontWeight.w700, color: Color(0xFFC2410C))),
                                                ],
                                              ),
                                            ),
                                          ),
                                        if (itemsList.isNotEmpty) ...[
                                          const Text('📦 Items Taken (Official Free):', style: TextStyle(fontWeight: FontWeight.bold, fontSize: 11, color: Color(0xFF475569))),
                                          const SizedBox(height: 4),
                                          ...itemsList.map((it) => Padding(
                                                padding: const EdgeInsets.only(bottom: 2),
                                                child: Text('• ${it['item_name']}: ${it['quantity']} pcs (₹${it['total_value']})', style: const TextStyle(fontSize: 11)),
                                              )),
                                          const SizedBox(height: 8),
                                        ],
                                        if (actList.isNotEmpty) ...[
                                          Text('🕒 Full Official Purchase & Copy History (${actList.length} visits):', style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 11, color: Color(0xFF9A3412))),
                                          const SizedBox(height: 4),
                                          ...actList.map((a) => Padding(
                                                padding: const EdgeInsets.only(bottom: 4),
                                                child: Text(
                                                  '${a['timestamp']} • ${a['receipt_no']} • ${a['summary']} (${a['purpose']})',
                                                  style: const TextStyle(fontSize: 10.5, color: Color(0xFF475569)),
                                                ),
                                              )),
                                        ],
                                      ],
                                    ),
                                  ),
                                ],
                              ),
                            );
                          }).toList())),
                  ],
                ],
              ),
            ),
          ),
          const SizedBox(height: 16),

          // ================= LIVE UNIFIED COUNTER FEED =================
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              const Text(
                '📋 Live Counter Feed',
                style: TextStyle(fontSize: 15, fontWeight: FontWeight.w900, color: Color(0xFFC2410C)),
              ),
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
                decoration: BoxDecoration(
                  color: const Color(0xFFDBEAFE),
                  borderRadius: BorderRadius.circular(12),
                ),
                child: Text(
                  '${filteredSales.length} Transactions',
                  style: const TextStyle(fontSize: 11, fontWeight: FontWeight.bold, color: Color(0xFF9A3412)),
                ),
              ),
            ],
          ),
          const SizedBox(height: 8),

          // Feed Filter Chips
          SingleChildScrollView(
            scrollDirection: Axis.horizontal,
            child: Row(
              children: [
                _buildFeedFilterChip('All', 'ALL'),
                const SizedBox(width: 6),
                _buildFeedFilterChip('🛒 Paid Sales', 'PAID'),
                const SizedBox(width: 6),
                _buildFeedFilterChip('🏛️ Staff Free', 'STAFF'),
                const SizedBox(width: 6),
                _buildFeedFilterChip('📄 Copies', 'COPY'),
              ],
            ),
          ),
          const SizedBox(height: 10),

          if (filteredSales.isEmpty)
            const Card(
              color: Colors.white,
              child: Padding(
                padding: EdgeInsets.all(16.0),
                child: Center(
                  child: Text(
                    'No transactions match selected filter.',
                    style: TextStyle(color: Color(0xFF94A3B8), fontWeight: FontWeight.bold),
                  ),
                ),
              ),
            )
          else
            ...filteredSales.map((s) {
              final isStaffIssue = s['sale_type'] == 'STAFF_COLLEGE_ISSUE' || s['payment_mode'] == 'Free_Staff_College';
              final isOfficial = s['sale_type'] == 'COPY_OFFICIAL' || s['payment_mode'] == 'Free_Official';
              final isCopyPaid = s['sale_type'] == 'COPY_PAID';

              Color cardBorder = const Color(0xFFE2E8F0);
              Color avatarBg = const Color(0xFFDBEAFE);
              String icon = '🛒';
              String title = s['items'] ?? s['receipt_no'] ?? 'Store Sale';
              String subtitle = '${s['timestamp']} • Op: ${s['staff_name']}';
              String trailingText = '₹${s['total_amount']}';
              Color trailingColor = const Color(0xFFEA580C);

              if (isStaffIssue) {
                cardBorder = const Color(0xFFC7D2FE);
                avatarBg = const Color(0xFFEEF2FF);
                icon = '🏛️';
                title = '👤 ${s['customer_staff_id'] ?? 'STF'} • ${s['customer_staff_name'] ?? 'Staff'} (${s['department'] ?? 'General'})';
                subtitle = 'Items: ${s['items']} • Reason: ${s['purpose'] ?? 'College Use'}\n${s['timestamp']} • Op: ${s['staff_name']}';
                trailingText = 'FREE\n(Val: ₹${s['total_item_value'] ?? 0})';
                trailingColor = const Color(0xFF16A34A);
              } else if (isOfficial) {
                cardBorder = const Color(0xFFFDE68A);
                avatarBg = const Color(0xFFFEF3C7);
                icon = '📄';
                title = '👤 ${s['official_staff_name'] ?? 'Staff Member'} (${s['department'] ?? 'General'}) • ${s['num_copies'] ?? ''} sheets';
                subtitle = 'Reason: ${s['reason'] ?? 'Official copy'}\n${s['timestamp']} • Op: ${s['staff_name']}';
                trailingText = 'FREE';
                trailingColor = const Color(0xFF16A34A);
              } else if (isCopyPaid) {
                cardBorder = const Color(0xFFE9D5FF);
                avatarBg = const Color(0xFFF3E8FF);
                icon = '📄';
                title = 'Paid Photocopies: ${s['items'] ?? ''}';
                subtitle = '${s['timestamp']} • Op: ${s['staff_name']}';
                trailingText = '₹${s['total_amount']}';
                trailingColor = const Color(0xFF7E22CE);
              }

              return Card(
                color: Colors.white,
                elevation: 2,
                margin: const EdgeInsets.only(bottom: 8),
                shape: RoundedRectangleBorder(
                  borderRadius: BorderRadius.circular(10),
                  side: BorderSide(color: cardBorder, width: isStaffIssue || isOfficial ? 1.5 : 1),
                ),
                child: ListTile(
                  contentPadding: const EdgeInsets.symmetric(horizontal: 14, vertical: 4),
                  leading: CircleAvatar(
                    backgroundColor: avatarBg,
                    child: Text(icon, style: const TextStyle(fontSize: 18)),
                  ),
                  title: Text(
                    title,
                    style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 13, color: Color(0xFF0F172A)),
                  ),
                  subtitle: Padding(
                    padding: const EdgeInsets.only(top: 4.0),
                    child: Text(subtitle, style: const TextStyle(fontSize: 11, color: Color(0xFF64748B))),
                  ),
                  trailing: Text(
                    trailingText,
                    textAlign: TextAlign.right,
                    style: TextStyle(fontWeight: FontWeight.w900, fontSize: 13, color: trailingColor),
                  ),
                ),
              );
            }),
        ],
      ),
    );
  }

  Widget _buildPresetChip(String label, String preset) {
    final active = _activePreset == preset;
    return ChoiceChip(
      label: Text(label, style: TextStyle(fontSize: 11, fontWeight: FontWeight.bold, color: active ? Colors.white : const Color(0xFF334155))),
      selected: active,
      selectedColor: const Color(0xFF4338CA),
      backgroundColor: const Color(0xFFFAF9F7),
      onSelected: (_) => _setPreset(preset),
    );
  }

  Widget _buildFeedFilterChip(String label, String filter) {
    final active = _feedFilter == filter;
    return ChoiceChip(
      label: Text(label, style: TextStyle(fontSize: 11, fontWeight: FontWeight.bold, color: active ? Colors.white : const Color(0xFF334155))),
      selected: active,
      selectedColor: const Color(0xFFC2410C),
      backgroundColor: const Color(0xFFFAF9F7),
      onSelected: (_) => setState(() => _feedFilter = filter),
    );
  }

  Widget _buildMiniStat(String title, String val, Color color) {
    return Column(
      children: [
        Text(title, style: const TextStyle(fontSize: 9.5, fontWeight: FontWeight.bold, color: Color(0xFF64748B))),
        const SizedBox(height: 2),
        Text(val, style: TextStyle(fontSize: 13, fontWeight: FontWeight.w900, color: color)),
      ],
    );
  }

  Widget _buildMetricCard(String title, String val, String sub, Color color) {
    return Card(
      color: Colors.white,
      elevation: 2,
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(10)),
      child: Padding(
        padding: const EdgeInsets.all(14),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(title, style: const TextStyle(fontSize: 12, fontWeight: FontWeight.bold, color: Color(0xFF64748B))),
            const SizedBox(height: 6),
            Text(val, style: TextStyle(fontSize: 22, fontWeight: FontWeight.w900, color: color)),
            const SizedBox(height: 4),
            Text(sub, style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w600, color: Color(0xFF475569))),
          ],
        ),
      ),
    );
  }
}

// ---------------- TRANSACTIONS TAB ----------------
class TransactionsTab extends StatefulWidget {
  final String baseUrl;
  const TransactionsTab({super.key, required this.baseUrl});

  @override
  State<TransactionsTab> createState() => _TransactionsTabState();
}

class _TransactionsTabState extends State<TransactionsTab> {
  List<dynamic> _transactions = [];
  bool _loading = true;
  double _periodRevenue = 0.0;
  DateTime _startDate = DateTime.now();
  DateTime _endDate = DateTime.now();

  @override
  void initState() {
    super.initState();
    _fetch();
  }

  Future<void> _fetch() async {
    setState(() => _loading = true);
    final sStr = DateFormat('yyyy-MM-dd').format(_startDate);
    final eStr = DateFormat('yyyy-MM-dd').format(_endDate);
    try {
      final res = await ChairmanSession.get(Uri.parse('${widget.baseUrl}/api/transactions?start_date=$sStr&end_date=$eStr&limit=150'));
      if (res.statusCode == 200) {
        final data = json.decode(res.body);
        setState(() {
          _transactions = data['transactions'] ?? [];
          _periodRevenue = (data['total_revenue'] as num?)?.toDouble() ?? 0.0;
          _loading = false;
        });
      }
    } catch (_) {
      setState(() => _loading = false);
    }
  }

  Future<void> _pickDateRange() async {
    final picked = await showDateRangePicker(
      context: context,
      firstDate: DateTime(2023),
      lastDate: DateTime(2030),
      initialDateRange: DateTimeRange(start: _startDate, end: _endDate),
    );
    if (picked != null) {
      setState(() {
        _startDate = picked.start;
        _endDate = picked.end;
      });
      _fetch();
    }
  }

  @override
  Widget build(BuildContext context) {
    final sStr = DateFormat('dd MMM').format(_startDate);
    final eStr = DateFormat('dd MMM yyyy').format(_endDate);
    final isSameDay = (_startDate.year == _endDate.year && _startDate.month == _endDate.month && _startDate.day == _endDate.day);
    final rangeLabel = isSameDay ? DateFormat('dd MMM yyyy').format(_startDate) : '$sStr - $eStr';

    return Column(
      children: [
        Container(
          padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
          decoration: const BoxDecoration(
            color: Colors.white,
            border: Border(bottom: BorderSide(color: Color(0xFFE2E8F0))),
          ),
          child: Row(
            children: [
              Expanded(
                child: InkWell(
                  onTap: _pickDateRange,
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Row(
                        children: [
                          const Icon(Icons.calendar_month, size: 16, color: Color(0xFFEA580C)),
                          const SizedBox(width: 6),
                          Text(
                            rangeLabel,
                            style: const TextStyle(fontWeight: FontWeight.w900, fontSize: 13.5, color: Color(0xFF0F172A)),
                          ),
                          const SizedBox(width: 4),
                          const Icon(Icons.arrow_drop_down, size: 16, color: Color(0xFF64748B)),
                        ],
                      ),
                      const SizedBox(height: 2),
                      Text(
                        'Total: ₹${_periodRevenue.toStringAsFixed(2)} • ${_transactions.length} records',
                        style: const TextStyle(fontSize: 11, fontWeight: FontWeight.bold, color: Color(0xFF10B981)),
                      ),
                    ],
                  ),
                ),
              ),
              IconButton(
                icon: const Icon(Icons.date_range, color: Color(0xFFEA580C)),
                tooltip: 'Select Custom Date Range',
                onPressed: _pickDateRange,
              ),
              IconButton(
                icon: const Icon(Icons.table_view, color: Color(0xFF059669)),
                tooltip: 'Export Excel',
                onPressed: () {
                  final fmt = DateFormat('yyyy-MM-dd');
                  ChairmanSession.openReport(context, widget.baseUrl, '/api/transactions/export', {
                    'start_date': fmt.format(_startDate),
                    'end_date': fmt.format(_endDate),
                  });
                },
              ),
              IconButton(
                icon: const Icon(Icons.picture_as_pdf, color: Color(0xFFC2410C)),
                tooltip: 'Export PDF',
                onPressed: () {
                  final fmt = DateFormat('yyyy-MM-dd');
                  ChairmanSession.openReport(context, widget.baseUrl, '/api/transactions/export-pdf', {
                    'start_date': fmt.format(_startDate),
                    'end_date': fmt.format(_endDate),
                  });
                },
              ),
              IconButton(
                icon: const Icon(Icons.refresh),
                tooltip: 'Refresh',
                onPressed: _fetch,
              ),
            ],
          ),
        ),
        Expanded(
          child: _loading
              ? const Center(child: CircularProgressIndicator())
              : _transactions.isEmpty
                  ? const Center(child: Text('No transactions recorded in selected date range.'))
                  : ListView.builder(
                      itemCount: _transactions.length,
                      itemBuilder: (context, idx) {
                        final t = _transactions[idx];
                        final isOfficial = t['sale_type'] == 'COPY_OFFICIAL' || t['payment_mode'] == 'Free_Official';
                        final isCopyPaid = t['sale_type'] == 'COPY_PAID';
                        return Card(
                          margin: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
                          elevation: 2,
                          shape: RoundedRectangleBorder(
                            borderRadius: BorderRadius.circular(10),
                            side: BorderSide(
                              color: isOfficial ? const Color(0xFFFDE68A) : const Color(0xFFE2E8F0),
                              width: isOfficial ? 1.5 : 1,
                            ),
                          ),
                          child: ListTile(
                            leading: CircleAvatar(
                              backgroundColor: isOfficial
                                  ? const Color(0xFFFEF3C7)
                                  : isCopyPaid
                                      ? const Color(0xFFF3E8FF)
                                      : const Color(0xFFDBEAFE),
                              child: Text(
                                isOfficial
                                    ? '🏛️'
                                    : isCopyPaid
                                        ? '📄'
                                        : (t['payment_mode'] == 'Cash' ? '💵' : t['payment_mode'] == 'UPI' ? '📱' : '💳'),
                                style: const TextStyle(fontSize: 18),
                              ),
                            ),
                            title: Text(
                              (isOfficial && t['official_staff_name'] != null && t['official_staff_name'].toString().isNotEmpty)
                                  ? '👤 ${t['official_staff_name']} (${t['department'] ?? 'Official'}) • ${t['num_copies'] ?? ''} sheets'
                                  : (t['items_summary'] ?? t['notes'] ?? t['sale_type'] ?? 'Store Item'),
                              style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 13, color: Color(0xFF0F172A)),
                            ),
                            subtitle: Padding(
                              padding: const EdgeInsets.only(top: 3.0),
                              child: Text(
                                (isOfficial && t['reason'] != null && t['reason'].toString().isNotEmpty)
                                    ? '${t['timestamp']} • Operator: ${t['staff_name']} • Reason: ${t['reason']}'
                                    : '${t['timestamp']} • Staff: ${t['staff_name']} • Ref: ${t['receipt_no']}',
                                style: const TextStyle(fontSize: 11, color: Color(0xFF64748B)),
                              ),
                            ),
                            trailing: Text(
                              isOfficial ? 'FREE' : '₹${t['total_amount']}',
                              style: TextStyle(
                                fontWeight: FontWeight.w900,
                                fontSize: 15,
                                color: isOfficial ? const Color(0xFF16A34A) : const Color(0xFFC2410C),
                              ),
                            ),
                          ),
                        );
                      },
                    ),
        ),
      ],
    );
  }
}

// ---------------- PAPER AUDIT TAB ----------------
class PaperAuditTab extends StatefulWidget {
  final String baseUrl;
  const PaperAuditTab({super.key, required this.baseUrl});

  @override
  State<PaperAuditTab> createState() => _PaperAuditTabState();
}

class _PaperAuditTabState extends State<PaperAuditTab> {
  Map<String, dynamic>? _auditData;
  bool _loading = true;
  String _date = DateFormat('yyyy-MM-dd').format(DateTime.now());

  @override
  void initState() {
    super.initState();
    _fetch();
  }

  Future<void> _fetch() async {
    setState(() => _loading = true);
    try {
      final res = await ChairmanSession.get(Uri.parse('${widget.baseUrl}/api/paper-audit?date=$_date'));
      if (res.statusCode == 200) {
        setState(() {
          _auditData = json.decode(res.body);
          _loading = false;
        });
      }
    } catch (_) {
      setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    if (_loading) return const Center(child: CircularProgressIndicator());
    final d = _auditData!;
    final summary = d['summary'] ?? {};
    final officialLogs = (d['official_logs'] as List<dynamic>?) ?? [];

    return ListView(
      padding: const EdgeInsets.all(14),
      children: [
        // Date Selector Row
        Card(
          child: Padding(
            padding: const EdgeInsets.all(8.0),
            child: Row(
              children: [
                const Text('Audit Date: ', style: TextStyle(fontWeight: FontWeight.bold)),
                Text(_date, style: const TextStyle(fontWeight: FontWeight.bold, color: Color(0xFFC2410C))),
                const Spacer(),
                IconButton(
                  icon: const Icon(Icons.calendar_month),
                  onPressed: () async {
                    final picked = await showDatePicker(
                      context: context,
                      initialDate: DateTime.parse(_date),
                      firstDate: DateTime(2020),
                      lastDate: DateTime(2030),
                    );
                    if (picked != null) {
                      setState(() => _date = DateFormat('yyyy-MM-dd').format(picked));
                      _fetch();
                    }
                  },
                ),
                IconButton(
                  icon: const Icon(Icons.table_view, color: Color(0xFF059669)),
                  tooltip: 'Export Excel',
                  onPressed: () => ChairmanSession.openReport(context, widget.baseUrl, '/api/paper-audit/export', {'date': _date}),
                ),
                IconButton(
                  icon: const Icon(Icons.picture_as_pdf, color: Color(0xFFC2410C)),
                  tooltip: 'Export PDF',
                  onPressed: () => ChairmanSession.openReport(context, widget.baseUrl, '/api/paper-audit/export-pdf', {'date': _date}),
                ),
                IconButton(icon: const Icon(Icons.refresh), onPressed: _fetch),
              ],
            ),
          ),
        ),
        const SizedBox(height: 10),

        // Summary Cards
        Row(
          children: [
            Expanded(
              child: Card(
                color: const Color(0xFFDCFCE7),
                child: Padding(
                  padding: const EdgeInsets.all(12),
                  child: Column(
                    children: [
                      const Text('Paid Copies', style: TextStyle(fontWeight: FontWeight.bold, color: Color(0xFF166534))),
                      Text('${summary['paid_copies'] ?? 0}', style: const TextStyle(fontSize: 22, fontWeight: FontWeight.bold, color: Color(0xFF166534))),
                      Text('₹${summary['paid_revenue'] ?? 0}', style: const TextStyle(fontSize: 12, fontWeight: FontWeight.bold)),
                    ],
                  ),
                ),
              ),
            ),
            const SizedBox(width: 10),
            Expanded(
              child: Card(
                color: const Color(0xFFFFEDD5),
                child: Padding(
                  padding: const EdgeInsets.all(12),
                  child: Column(
                    children: [
                      const Text('Official (Free)', style: TextStyle(fontWeight: FontWeight.bold, color: Color(0xFF9A3412))),
                      Text('${summary['official_copies'] ?? 0}', style: const TextStyle(fontSize: 22, fontWeight: FontWeight.bold, color: Color(0xFF9A3412))),
                      const Text('Institutional use', style: TextStyle(fontSize: 11)),
                    ],
                  ),
                ),
              ),
            ),
          ],
        ),

        const SizedBox(height: 16),
        const Text(
          'Audited Official Free Copies (Staff & Reason)',
          style: TextStyle(fontWeight: FontWeight.bold, fontSize: 16, color: Color(0xFFC2410C)),
        ),
        const SizedBox(height: 8),

        if (officialLogs.isEmpty)
          const Padding(
            padding: EdgeInsets.all(16.0),
            child: Text('No official copies logged for this date.', textAlign: TextAlign.center),
          )
        else
          ...officialLogs.map((log) => Card(
                margin: const EdgeInsets.only(bottom: 8),
                shape: RoundedRectangleBorder(
                  borderRadius: BorderRadius.circular(8),
                  side: const BorderSide(color: Color(0xFFEA580C), width: 1.5),
                ),
                child: Padding(
                  padding: const EdgeInsets.all(12),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Row(
                        mainAxisAlignment: MainAxisAlignment.spaceBetween,
                        children: [
                          Text('👤 ${log['official_staff_name'] ?? 'Staff'}', style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 15)),
                          Container(
                            padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
                            decoration: BoxDecoration(color: const Color(0xFFFFEDD5), borderRadius: BorderRadius.circular(6)),
                            child: Text('${log['num_copies']} COPIES', style: const TextStyle(fontWeight: FontWeight.bold, color: Color(0xFF9A3412))),
                          ),
                        ],
                      ),
                      const SizedBox(height: 4),
                      Text('Dept: ${log['department'] ?? 'General'}  •  Time: ${log['timestamp']}', style: const TextStyle(fontSize: 12, color: Color(0xFF64748B))),
                      const SizedBox(height: 6),
                      Text('Reason: ${log['reason'] ?? 'Not specified'}', style: const TextStyle(fontWeight: FontWeight.w600, fontSize: 13, color: Color(0xFF0F172A))),
                      const SizedBox(height: 4),
                      Text('Operator: ${log['operator_staff_name']}', style: const TextStyle(fontSize: 11, color: Color(0xFF94A3B8))),
                    ],
                  ),
                ),
              )),
      ],
    );
  }
}

// ---------------- DEDICATED STAFF OFFICIAL PURCHASE HISTORY TAB ----------------
class StaffHistoryTab extends StatefulWidget {
  final String baseUrl;
  final String selectedInstitutionId;
  const StaffHistoryTab({super.key, required this.baseUrl, this.selectedInstitutionId = 'all'});

  @override
  State<StaffHistoryTab> createState() => _StaffHistoryTabState();
}

class _StaffHistoryTabState extends State<StaffHistoryTab> {
  Map<String, dynamic>? _data;
  bool _loading = true;
  String _preset = 'all';
  DateTime _startDate = DateTime(2025, 1, 1);
  DateTime _endDate = DateTime(2030, 12, 31);
  String _sortBy = 'value_desc';
  String _dept = '';
  final TextEditingController _searchCtrl = TextEditingController();

  @override
  void initState() {
    super.initState();
    _fetch();
  }

  @override
  void didUpdateWidget(covariant StaffHistoryTab oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.selectedInstitutionId != widget.selectedInstitutionId) {
      _fetch();
    }
  }

  @override
  void dispose() {
    _searchCtrl.dispose();
    super.dispose();
  }

  void _applyPreset(String p) {
    final now = DateTime.now();
    setState(() {
      _preset = p;
      if (p == 'all') {
        _startDate = DateTime(2025, 1, 1);
        _endDate = DateTime(2030, 12, 31);
      } else if (p == 'today') {
        _startDate = now;
        _endDate = now;
      } else if (p == '7days') {
        _startDate = now.subtract(const Duration(days: 7));
        _endDate = now;
      } else if (p == 'month') {
        _startDate = DateTime(now.year, now.month, 1);
        _endDate = now;
      }
    });
    _fetch();
  }

  Future<void> _pickRange() async {
    final picked = await showDateRangePicker(
      context: context,
      firstDate: DateTime(2024),
      lastDate: DateTime(2032),
      initialDateRange: DateTimeRange(
        start: _preset == 'all' ? DateTime.now().subtract(const Duration(days: 30)) : _startDate,
        end: _preset == 'all' ? DateTime.now() : _endDate,
      ),
    );
    if (picked != null) {
      setState(() {
        _preset = 'custom';
        _startDate = picked.start;
        _endDate = picked.end;
      });
      _fetch();
    }
  }

  Future<void> _fetch() async {
    setState(() => _loading = true);
    final fmt = DateFormat('yyyy-MM-dd');
    final sStr = fmt.format(_startDate);
    final eStr = fmt.format(_endDate);
    final q = _searchCtrl.text.trim();
    final instParam = widget.selectedInstitutionId != 'all' ? '&institution_id=${widget.selectedInstitutionId}' : '';
    final deptParam = _dept.isNotEmpty ? '&department=${Uri.encodeComponent(_dept)}' : '';
    final uri = Uri.parse(
      '${widget.baseUrl}/api/staff-usage?start_date=$sStr&end_date=$eStr&sort_by=$_sortBy&search=${Uri.encodeComponent(q)}$deptParam$instParam',
    );
    try {
      final res = await ChairmanSession.get(uri, timeout: const Duration(seconds: 6));
      if (res.statusCode == 200 && mounted) {
        setState(() {
          _data = json.decode(res.body) as Map<String, dynamic>;
          _loading = false;
        });
      } else if (mounted) {
        setState(() => _loading = false);
      }
    } catch (_) {
      if (mounted) setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final list = (_data?['staff_list'] as List?) ?? [];
    final summary = (_data?['summary'] as Map<String, dynamic>?) ?? {};
    final depts = ((_data?['departments'] as List?) ?? []).map((e) => e.toString()).toList();
    final currentDept = depts.contains(_dept) ? _dept : '';

    return RefreshIndicator(
      onRefresh: _fetch,
      child: ListView(
        padding: const EdgeInsets.all(14),
        children: [
          Card(
            color: Colors.white,
            child: Padding(
              padding: const EdgeInsets.all(14),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      const Expanded(
                        child: Text(
                          '🏛️ Staff Official Purchase History',
                          style: TextStyle(fontWeight: FontWeight.w900, fontSize: 15, color: Color(0xFF9A3412)),
                        ),
                      ),
                      IconButton(
                        icon: const Icon(Icons.date_range, color: Color(0xFFEA580C)),
                        tooltip: 'Pick Custom Dates',
                        onPressed: _pickRange,
                      ),
                    ],
                  ),
                  TextField(
                    controller: _searchCtrl,
                    decoration: InputDecoration(
                      hintText: 'Search Staff ID, Name, Phone, Dept, or Item...',
                      prefixIcon: const Icon(Icons.search, size: 20),
                      isDense: true,
                      border: OutlineInputBorder(borderRadius: BorderRadius.circular(8)),
                    ),
                    onSubmitted: (_) => _fetch(),
                  ),
                  const SizedBox(height: 8),
                  Row(
                    children: [
                      Expanded(
                        child: DropdownButtonFormField<String>(
                          initialValue: _sortBy,
                          isExpanded: true,
                          decoration: InputDecoration(
                            isDense: true,
                            contentPadding: const EdgeInsets.symmetric(horizontal: 10, vertical: 8),
                            border: OutlineInputBorder(borderRadius: BorderRadius.circular(8)),
                          ),
                          style: const TextStyle(fontSize: 11.5, fontWeight: FontWeight.w700, color: Color(0xFF0F172A)),
                          items: const [
                            DropdownMenuItem(value: 'value_desc', child: Text('Sort: Value ↓', overflow: TextOverflow.ellipsis)),
                            DropdownMenuItem(value: 'name_asc', child: Text('Sort: Name A-Z', overflow: TextOverflow.ellipsis)),
                            DropdownMenuItem(value: 'id_asc', child: Text('Sort: Staff ID', overflow: TextOverflow.ellipsis)),
                            DropdownMenuItem(value: 'dept_asc', child: Text('Sort: Dept A-Z', overflow: TextOverflow.ellipsis)),
                            DropdownMenuItem(value: 'copies_desc', child: Text('Sort: Copies ↓', overflow: TextOverflow.ellipsis)),
                            DropdownMenuItem(value: 'visits_desc', child: Text('Sort: Visits ↓', overflow: TextOverflow.ellipsis)),
                            DropdownMenuItem(value: 'recent_desc', child: Text('Sort: Latest', overflow: TextOverflow.ellipsis)),
                          ],
                          onChanged: (v) {
                            if (v != null) {
                              setState(() => _sortBy = v);
                              _fetch();
                            }
                          },
                        ),
                      ),
                      const SizedBox(width: 8),
                      Expanded(
                        child: DropdownButtonFormField<String>(
                          initialValue: currentDept,
                          isExpanded: true,
                          decoration: InputDecoration(
                            isDense: true,
                            contentPadding: const EdgeInsets.symmetric(horizontal: 10, vertical: 8),
                            border: OutlineInputBorder(borderRadius: BorderRadius.circular(8)),
                          ),
                          style: const TextStyle(fontSize: 11.5, fontWeight: FontWeight.w700, color: Color(0xFF0F172A)),
                          items: [
                            const DropdownMenuItem(value: '', child: Text('All Departments', overflow: TextOverflow.ellipsis)),
                            ...depts.map((d) => DropdownMenuItem(value: d, child: Text(d, overflow: TextOverflow.ellipsis))),
                          ],
                          onChanged: (v) {
                            setState(() => _dept = v ?? '');
                            _fetch();
                          },
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 8),
                  SingleChildScrollView(
                    scrollDirection: Axis.horizontal,
                    child: Row(
                      children: [
                        for (final entry in [('All Time', 'all'), ('Today', 'today'), ('7 Days', '7days'), ('Month', 'month')]) ...[
                          ChoiceChip(
                            label: Text(
                              entry.$1,
                              style: TextStyle(fontSize: 11, fontWeight: FontWeight.bold, color: _preset == entry.$2 ? Colors.white : const Color(0xFF334155)),
                            ),
                            selected: _preset == entry.$2,
                            selectedColor: const Color(0xFFEA580C),
                            backgroundColor: const Color(0xFFFAF9F7),
                            onSelected: (_) => _applyPreset(entry.$2),
                          ),
                          const SizedBox(width: 6),
                        ],
                      ],
                    ),
                  ),
                  const SizedBox(height: 10),
                  Row(
                    children: [
                      Expanded(child: Text('Staff: ${summary['total_staff_count'] ?? 0}', style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 12, color: Color(0xFFC2410C)))),
                      Expanded(child: Text('Value: ₹${summary['grand_total_items_value'] ?? 0}', style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 12, color: Color(0xFF16A34A)))),
                      Expanded(child: Text('Copies: ${summary['grand_total_copies_sheets'] ?? 0}', style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 12, color: Color(0xFFB45309)))),
                    ],
                  ),
                  const SizedBox(height: 10),
                  _buildExportActionPills(
                    onExcel: () {
                      final fmt = DateFormat('yyyy-MM-dd');
                      final qp = <String, String>{
                        'start_date': fmt.format(_startDate),
                        'end_date': fmt.format(_endDate),
                      };
                      if (widget.selectedInstitutionId != 'all') qp['institution_id'] = widget.selectedInstitutionId;
                      ChairmanSession.openReport(context, widget.baseUrl, '/api/staff-usage/export', qp);
                    },
                    onPdf: () {
                      final fmt = DateFormat('yyyy-MM-dd');
                      final qp = <String, String>{
                        'start_date': fmt.format(_startDate),
                        'end_date': fmt.format(_endDate),
                      };
                      if (widget.selectedInstitutionId != 'all') qp['institution_id'] = widget.selectedInstitutionId;
                      ChairmanSession.openReport(context, widget.baseUrl, '/api/staff-usage/export-pdf', qp);
                    },
                  ),
                ],
              ),
            ),
          ),
          const SizedBox(height: 10),
          if (_loading)
            const Padding(padding: EdgeInsets.all(32), child: Center(child: CircularProgressIndicator()))
          else if (list.isEmpty)
            const Card(child: Padding(padding: EdgeInsets.all(24), child: Center(child: Text('No official staff records found for selected dates.'))))
          else
            ...list.map((st) {
              final itemsList = (st['items_breakdown'] as List?) ?? [];
              final actList = (st['activity'] as List?) ?? [];
              final phone = (st['staff_phone'] ?? '').toString().trim();
              return Card(
                color: Colors.white,
                margin: const EdgeInsets.only(bottom: 10),
                child: ExpansionTile(
                  initiallyExpanded: list.length <= 3,
                  title: Text('${st['staff_name']} (${st['staff_id']})', style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 13.5)),
                  subtitle: Text(
                    '${st['department']}${phone.isNotEmpty ? ' • 📞 $phone' : ''}\n${st['total_items_count']} items • ${st['total_copies_sheets']} copies',
                    style: const TextStyle(fontSize: 11, color: Color(0xFF64748B)),
                  ),
                  trailing: Text('₹${st['total_items_value']}', style: const TextStyle(fontWeight: FontWeight.w900, color: Color(0xFF16A34A), fontSize: 13.5)),
                  children: [
                    Padding(
                      padding: const EdgeInsets.fromLTRB(14, 0, 14, 12),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          if (phone.isNotEmpty)
                            TextButton.icon(
                              onPressed: () async {
                                final u = Uri.parse('tel:$phone');
                                if (await canLaunchUrl(u)) await launchUrl(u);
                              },
                              icon: const Icon(Icons.phone, size: 15, color: Color(0xFF16A34A)),
                              label: Text('Call $phone', style: const TextStyle(color: Color(0xFFC2410C), fontWeight: FontWeight.w800, fontSize: 12)),
                            ),
                          if (itemsList.isNotEmpty) ...[
                            const Text('📦 Items Summary:', style: TextStyle(fontWeight: FontWeight.w800, fontSize: 11.5, color: Color(0xFF9A3412))),
                            ...itemsList.map((it) => Text('• ${it['item_name']}: ${it['quantity']} pcs (₹${it['total_value']})', style: const TextStyle(fontSize: 11.5))),
                            const SizedBox(height: 8),
                          ],
                          const Text('🕒 Full Purchase & Copy History:', style: TextStyle(fontWeight: FontWeight.w800, fontSize: 11.5, color: Color(0xFFC2410C))),
                          ...actList.map((a) => Padding(
                                padding: const EdgeInsets.only(top: 4),
                                child: Text('${a['timestamp']} • ${a['receipt_no']}\n${a['summary']} (${a['purpose']})', style: const TextStyle(fontSize: 11, color: Color(0xFF475569))),
                              )),
                        ],
                      ),
                    ),
                  ],
                ),
              );
            }),
        ],
      ),
    );
  }
}

// ---------------- DEDICATED CASH VS UPI TAB ----------------
class CashUpiTab extends StatefulWidget {
  final String baseUrl;
  final String selectedInstitutionId;
  const CashUpiTab({super.key, required this.baseUrl, this.selectedInstitutionId = 'all'});

  @override
  State<CashUpiTab> createState() => _CashUpiTabState();
}

class _CashUpiTabState extends State<CashUpiTab> {
  Map<String, dynamic>? _data;
  bool _loading = true;
  String _preset = 'today';
  DateTime _startDate = DateTime.now();
  DateTime _endDate = DateTime.now();

  @override
  void initState() {
    super.initState();
    _fetch();
  }

  @override
  void didUpdateWidget(covariant CashUpiTab oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.selectedInstitutionId != widget.selectedInstitutionId) {
      _fetch();
    }
  }

  void _applyPreset(String p) {
    final now = DateTime.now();
    setState(() {
      _preset = p;
      if (p == 'today') {
        _startDate = now;
        _endDate = now;
      } else if (p == '7days') {
        _startDate = now.subtract(const Duration(days: 7));
        _endDate = now;
      } else if (p == 'month') {
        _startDate = DateTime(now.year, now.month, 1);
        _endDate = now;
      } else if (p == 'all') {
        _startDate = DateTime(2025, 1, 1);
        _endDate = DateTime(2030, 12, 31);
      }
    });
    _fetch();
  }

  Future<void> _pickRange() async {
    final picked = await showDateRangePicker(
      context: context,
      firstDate: DateTime(2024),
      lastDate: DateTime(2032),
      initialDateRange: DateTimeRange(start: _startDate, end: _endDate),
    );
    if (picked != null) {
      setState(() {
        _preset = 'custom';
        _startDate = picked.start;
        _endDate = picked.end;
      });
      _fetch();
    }
  }

  Future<void> _fetch() async {
    setState(() => _loading = true);
    final fmt = DateFormat('yyyy-MM-dd');
    final sStr = fmt.format(_startDate);
    final eStr = fmt.format(_endDate);
    final instParam = widget.selectedInstitutionId != 'all' ? '&institution_id=${widget.selectedInstitutionId}' : '';
    final uri = Uri.parse('${widget.baseUrl}/api/financial/cash-upi?start_date=$sStr&end_date=$eStr$instParam');
    try {
      final res = await ChairmanSession.get(uri, timeout: const Duration(seconds: 6));
      if (res.statusCode == 200 && mounted) {
        setState(() {
          _data = json.decode(res.body) as Map<String, dynamic>;
          _loading = false;
        });
      } else if (mounted) {
        setState(() => _loading = false);
      }
    } catch (_) {
      if (mounted) setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final cashTot = (_data?['cash_total'] as num?)?.toDouble() ?? 0.0;
    final upiTot = (_data?['upi_total'] as num?)?.toDouble() ?? 0.0;
    final cashPct = (_data?['cash_pct'] as num?)?.toDouble() ?? 0.0;
    final upiPct = (_data?['upi_pct'] as num?)?.toDouble() ?? 0.0;
    final cashTxs = (_data?['cash_transactions'] as List?) ?? [];
    final upiTxs = (_data?['upi_transactions'] as List?) ?? [];

    return RefreshIndicator(
      onRefresh: _fetch,
      child: ListView(
        padding: const EdgeInsets.all(14),
        children: [
          Card(
            color: Colors.white,
            child: Padding(
              padding: const EdgeInsets.all(14),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      const Expanded(
                        child: Text('💵 Cash vs 📱 UPI Reconciliation', style: TextStyle(fontWeight: FontWeight.w900, fontSize: 15, color: Color(0xFF0F172A))),
                      ),
                      IconButton(icon: const Icon(Icons.date_range, color: Color(0xFFEA580C)), onPressed: _pickRange),
                    ],
                  ),
                  SingleChildScrollView(
                    scrollDirection: Axis.horizontal,
                    child: Row(
                      children: [
                        for (final entry in [('Today', 'today'), ('7 Days', '7days'), ('Month', 'month'), ('All Time', 'all')]) ...[
                          ChoiceChip(
                            label: Text(entry.$1, style: TextStyle(fontSize: 11, fontWeight: FontWeight.bold, color: _preset == entry.$2 ? Colors.white : const Color(0xFF334155))),
                            selected: _preset == entry.$2,
                            selectedColor: const Color(0xFFEA580C),
                            backgroundColor: const Color(0xFFFAF9F7),
                            onSelected: (_) => _applyPreset(entry.$2),
                          ),
                          const SizedBox(width: 6),
                        ],
                      ],
                    ),
                  ),
                  const SizedBox(height: 12),
                  Row(
                    children: [
                      Expanded(
                        child: Container(
                          padding: const EdgeInsets.all(12),
                          decoration: BoxDecoration(
                            color: const Color(0xFFF0FDF4),
                            borderRadius: BorderRadius.circular(10),
                            border: Border.all(color: const Color(0xFF86EFAC), width: 1.5),
                          ),
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text('💵 CASH (${cashPct.toStringAsFixed(1)}%)', style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w900, color: Color(0xFF166534))),
                              const SizedBox(height: 4),
                              Text('₹${cashTot.toStringAsFixed(2)}', style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w900, color: Color(0xFF15803D))),
                              Text('${_data?['cash_count'] ?? 0} bills', style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w700, color: Color(0xFF166534))),
                            ],
                          ),
                        ),
                      ),
                      const SizedBox(width: 10),
                      Expanded(
                        child: Container(
                          padding: const EdgeInsets.all(12),
                          decoration: BoxDecoration(
                            color: const Color(0xFFFFF7ED),
                            borderRadius: BorderRadius.circular(10),
                            border: Border.all(color: const Color(0xFFFDBA74), width: 1.5),
                          ),
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text('📱 UPI (${upiPct.toStringAsFixed(1)}%)', style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w900, color: Color(0xFF9A3412))),
                              const SizedBox(height: 4),
                              Text('₹${upiTot.toStringAsFixed(2)}', style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w900, color: Color(0xFFC2410C))),
                              Text('${_data?['upi_count'] ?? 0} bills', style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w700, color: Color(0xFF9A3412))),
                            ],
                          ),
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 10),
                  _buildExportActionPills(
                    onExcel: () {
                      final fmt = DateFormat('yyyy-MM-dd');
                      final qp = <String, String>{
                        'start_date': fmt.format(_startDate),
                        'end_date': fmt.format(_endDate),
                      };
                      if (widget.selectedInstitutionId != 'all') qp['institution_id'] = widget.selectedInstitutionId;
                      ChairmanSession.openReport(context, widget.baseUrl, '/api/financial/cash-upi/export', qp);
                    },
                    onPdf: () {
                      final fmt = DateFormat('yyyy-MM-dd');
                      final qp = <String, String>{
                        'start_date': fmt.format(_startDate),
                        'end_date': fmt.format(_endDate),
                      };
                      if (widget.selectedInstitutionId != 'all') qp['institution_id'] = widget.selectedInstitutionId;
                      ChairmanSession.openReport(context, widget.baseUrl, '/api/financial/cash-upi/export-pdf', qp);
                    },
                  ),
                ],
              ),
            ),
          ),
          const SizedBox(height: 10),
          if (_loading)
            const Padding(padding: EdgeInsets.all(32), child: Center(child: CircularProgressIndicator()))
          else ...[
            Card(
              color: Colors.white,
              child: Padding(
                padding: const EdgeInsets.all(14),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Text('💵 Cash Transactions', style: TextStyle(fontWeight: FontWeight.w900, color: Color(0xFF166534), fontSize: 14)),
                    const SizedBox(height: 8),
                    if (cashTxs.isEmpty)
                      const Text('No Cash bills in selected dates.', style: TextStyle(color: Color(0xFF94A3B8), fontSize: 12))
                    else
                      ...cashTxs.take(40).map((t) => ListTile(
                            dense: true,
                            contentPadding: EdgeInsets.zero,
                            title: Text('${t['items_summary'] ?? 'Store Sale'}', style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 12.5)),
                            subtitle: Text('${t['receipt_no']} • ${t['timestamp']}', style: const TextStyle(fontSize: 10.5)),
                            trailing: Text('₹${t['total_amount']}', style: const TextStyle(fontWeight: FontWeight.w900, color: Color(0xFF15803D), fontSize: 13)),
                          )),
                  ],
                ),
              ),
            ),
            const SizedBox(height: 10),
            Card(
              color: Colors.white,
              child: Padding(
                padding: const EdgeInsets.all(14),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Text('📱 UPI / QR Transactions', style: TextStyle(fontWeight: FontWeight.w900, color: Color(0xFFC2410C), fontSize: 14)),
                    const SizedBox(height: 8),
                    if (upiTxs.isEmpty)
                      const Text('No UPI bills in selected dates.', style: TextStyle(color: Color(0xFF94A3B8), fontSize: 12))
                    else
                      ...upiTxs.take(40).map((t) => ListTile(
                            dense: true,
                            contentPadding: EdgeInsets.zero,
                            title: Text('${t['items_summary'] ?? 'Store Sale'}', style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 12.5)),
                            subtitle: Text('${t['receipt_no']} • ${t['timestamp']}', style: const TextStyle(fontSize: 10.5)),
                            trailing: Text('₹${t['total_amount']}', style: const TextStyle(fontWeight: FontWeight.w900, color: Color(0xFFC2410C), fontSize: 13)),
                          )),
                  ],
                ),
              ),
            ),
          ],
        ],
      ),
    );
  }
}

// ---------------- STOCK TAB ----------------
class StockTab extends StatefulWidget {
  final String baseUrl;
  final String selectedInstitutionId;
  const StockTab({super.key, required this.baseUrl, this.selectedInstitutionId = 'all'});

  @override
  State<StockTab> createState() => _StockTabState();
}

class _StockTabState extends State<StockTab> {
  List<dynamic> _items = [];
  bool _loading = true;
  String _filter = 'ALL';

  @override
  void initState() {
    super.initState();
    _fetch();
  }

  @override
  void didUpdateWidget(covariant StockTab oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.selectedInstitutionId != widget.selectedInstitutionId) {
      _fetch();
    }
  }

  Future<void> _fetch() async {
    setState(() => _loading = true);
    try {
      final instParam = widget.selectedInstitutionId != 'all' ? '&institution_id=${widget.selectedInstitutionId}' : '';
      final res = await ChairmanSession.get(Uri.parse('${widget.baseUrl}/api/inventory?filter=$_filter$instParam'));
      if (res.statusCode == 200) {
        final data = json.decode(res.body);
        setState(() {
          _items = data['items'] ?? [];
          _loading = false;
        });
      }
    } catch (_) {
      setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Column(
      children: [
        Container(
          padding: const EdgeInsets.all(10),
          color: Colors.white,
          child: Row(
            children: [
              const Text('Filter: ', style: TextStyle(fontWeight: FontWeight.bold)),
              DropdownButton<String>(
                value: _filter,
                items: const [
                  DropdownMenuItem(value: 'ALL', child: Text('All Items')),
                  DropdownMenuItem(value: 'OUT', child: Text('⚠️ Out of Stock')),
                  DropdownMenuItem(value: 'LOW', child: Text('⚡ Low Stock')),
                  DropdownMenuItem(value: 'IN', child: Text('In Stock')),
                ],
                onChanged: (val) {
                  if (val != null) {
                    setState(() => _filter = val);
                    _fetch();
                  }
                },
              ),
              const Spacer(),
              IconButton(
                icon: const Icon(Icons.table_view, color: Color(0xFF059669)),
                tooltip: 'Export Excel',
                onPressed: () {
                  final qp = <String, String>{};
                  if (widget.selectedInstitutionId != 'all') qp['institution_id'] = widget.selectedInstitutionId;
                  ChairmanSession.openReport(context, widget.baseUrl, '/api/inventory/export-excel', qp);
                },
              ),
              IconButton(
                icon: const Icon(Icons.picture_as_pdf, color: Color(0xFFC2410C)),
                tooltip: 'Export PDF',
                onPressed: () {
                  final qp = <String, String>{};
                  if (widget.selectedInstitutionId != 'all') qp['institution_id'] = widget.selectedInstitutionId;
                  ChairmanSession.openReport(context, widget.baseUrl, '/api/inventory/export-pdf', qp);
                },
              ),
              IconButton(icon: const Icon(Icons.refresh), onPressed: _fetch),
            ],
          ),
        ),
        Expanded(
          child: _loading
              ? const Center(child: CircularProgressIndicator())
              : ListView.builder(
                  itemCount: _items.length,
                  itemBuilder: (context, idx) {
                    final item = _items[idx];
                    final qty = item['stock_quantity'] as int;
                    final alert = item['min_alert_stock'] as int;

                    Color badgeColor = const Color(0xFFDCFCE7);
                    Color textColor = const Color(0xFF166534);
                    String statusText = 'IN STOCK';

                    if (qty <= 0) {
                      badgeColor = const Color(0xFFFEE2E2);
                      textColor = const Color(0xFF991B1B);
                      statusText = 'OUT OF STOCK';
                    } else if (qty <= alert) {
                      badgeColor = const Color(0xFFFEF3C7);
                      textColor = const Color(0xFF92400E);
                      statusText = 'LOW STOCK ($qty)';
                    }

                    return Card(
                      margin: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
                      child: ListTile(
                        title: Text(item['name'], style: const TextStyle(fontWeight: FontWeight.bold)),
                        subtitle: Text('${item['item_code']} • ${item['category']} • ₹${item['unit_price']}'),
                        trailing: Container(
                          padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
                          decoration: BoxDecoration(color: badgeColor, borderRadius: BorderRadius.circular(6)),
                          child: Text(
                            statusText,
                            style: TextStyle(fontWeight: FontWeight.bold, fontSize: 11, color: textColor),
                          ),
                        ),
                      ),
                    );
                  },
                ),
        ),
      ],
    );
  }
}

// ---------------- REQUESTS TAB ----------------
class RequestsTab extends StatefulWidget {
  final String baseUrl;
  const RequestsTab({super.key, required this.baseUrl});

  @override
  State<RequestsTab> createState() => _RequestsTabState();
}

class _RequestsTabState extends State<RequestsTab> {
  List<dynamic> _requests = [];
  bool _loading = true;

  @override
  void initState() {
    super.initState();
    _fetch();
  }

  Future<void> _fetch() async {
    setState(() => _loading = true);
    try {
      final res = await ChairmanSession.get(Uri.parse('${widget.baseUrl}/api/requests'));
      if (res.statusCode == 200) {
        final data = json.decode(res.body);
        setState(() {
          _requests = data['requests'] ?? [];
          _loading = false;
        });
      }
    } catch (_) {
      setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return _loading
        ? const Center(child: CircularProgressIndicator())
        : _requests.isEmpty
            ? const Center(child: Text('No item requests submitted by staff.'))
            : ListView.builder(
                padding: const EdgeInsets.all(12),
                itemCount: _requests.length,
                itemBuilder: (context, idx) {
                  final r = _requests[idx];
                  return Card(
                    margin: const EdgeInsets.only(bottom: 10),
                    child: Padding(
                      padding: const EdgeInsets.all(14),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Row(
                            mainAxisAlignment: MainAxisAlignment.spaceBetween,
                            children: [
                              Text('${r['item_name']} (Qty: ${r['quantity']})', style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 15)),
                              Text(r['status'], style: const TextStyle(fontWeight: FontWeight.bold, color: Color(0xFF9A3412))),
                            ],
                          ),
                          const SizedBox(height: 4),
                          Text('Category: ${r['category']}  •  Requested By: ${r['requested_by_staff_name']}', style: const TextStyle(fontSize: 12, color: Color(0xFF64748B))),
                          const SizedBox(height: 6),
                          Text('Reason: ${r['reason']}', style: const TextStyle(fontWeight: FontWeight.w500)),
                          if (r['admin_remarks'] != null) ...[
                            const SizedBox(height: 4),
                            Text('Admin Remark: ${r['admin_remarks']}', style: const TextStyle(color: Color(0xFF0369A1), fontWeight: FontWeight.bold, fontSize: 12)),
                          ],
                        ],
                      ),
                    ),
                  );
                },
              );
  }
}

// ---------------- IN-APP AUTO UPDATE DOWNLOAD & INSTALL DIALOG ----------------
class _InAppUpdateDialog extends StatefulWidget {
  final String installedVersion;
  final String latestVersion;
  final String sizeMb;
  final String releaseNotes;
  final String downloadUrl;

  const _InAppUpdateDialog({
    required this.installedVersion,
    required this.latestVersion,
    required this.sizeMb,
    required this.releaseNotes,
    required this.downloadUrl,
  });

  @override
  State<_InAppUpdateDialog> createState() => _InAppUpdateDialogState();
}

class _InAppUpdateDialogState extends State<_InAppUpdateDialog> {
  bool _downloading = false;
  int _progress = 0;
  String? _errorMsg;

  @override
  void initState() {
    super.initState();
    _updaterChannel.setMethodCallHandler((call) async {
      if (call.method == 'updateProgress' && mounted) {
        setState(() => _progress = (call.arguments as num?)?.toInt() ?? 0);
      }
    });
  }

  Future<void> _startAutoDownloadInstall() async {
    setState(() {
      _downloading = true;
      _progress = 0;
      _errorMsg = null;
    });
    try {
      await _updaterChannel.invokeMethod('downloadAndInstallApk', {'url': widget.downloadUrl});
      if (mounted) Navigator.of(context).pop();
    } on PlatformException catch (e) {
      if (mounted) {
        setState(() {
          _downloading = false;
          _errorMsg = e.message ?? 'Download failed';
        });
      }
    } catch (_) {
      // Fallback to external browser download if platform channel unavailable
      try {
        await launchUrl(Uri.parse(widget.downloadUrl), mode: LaunchMode.externalApplication);
        if (mounted) Navigator.of(context).pop();
      } catch (e2) {
        if (mounted) {
          setState(() {
            _downloading = false;
            _errorMsg = e2.toString();
          });
        }
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    return AlertDialog(
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14)),
      title: const Row(
        children: [
          Icon(Icons.system_update_rounded, color: Color(0xFFEA580C), size: 26),
          SizedBox(width: 8),
          Expanded(
            child: Text('App Update Available', style: TextStyle(fontWeight: FontWeight.w900, fontSize: 17, color: Color(0xFFC2410C))),
          ),
        ],
      ),
      content: Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            'New version v${widget.latestVersion} (${widget.sizeMb} MB) is ready.\nInstalled: v${widget.installedVersion}',
            style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 13, color: Color(0xFF0F172A)),
          ),
          const SizedBox(height: 8),
          Text(widget.releaseNotes, style: const TextStyle(fontSize: 12, color: Color(0xFF475569))),
          if (_downloading) ...[
            const SizedBox(height: 14),
            ClipRRect(
              borderRadius: BorderRadius.circular(4),
              child: LinearProgressIndicator(value: _progress > 0 ? _progress / 100.0 : null, minHeight: 8),
            ),
            const SizedBox(height: 6),
            Text(
              _progress > 0 ? 'Downloading & launching installer... $_progress%' : 'Connecting to store server...',
              style: const TextStyle(fontSize: 11.5, fontWeight: FontWeight.bold, color: Color(0xFF9A3412)),
            ),
          ],
          if (_errorMsg != null) ...[
            const SizedBox(height: 10),
            Text(_errorMsg!, style: const TextStyle(fontSize: 11.5, color: Color(0xFFDC2626), fontWeight: FontWeight.w700)),
          ],
        ],
      ),
      actions: [
        if (!_downloading)
          TextButton(
            onPressed: () => Navigator.of(context).pop(),
            child: const Text('Later'),
          ),
        ElevatedButton.icon(
          style: ElevatedButton.styleFrom(backgroundColor: const Color(0xFFEA580C), foregroundColor: Colors.white),
          icon: const Icon(Icons.download_for_offline_rounded, size: 18),
          label: Text(_downloading ? 'Downloading...' : 'Update & Install'),
          onPressed: _downloading ? null : _startAutoDownloadInstall,
        ),
      ],
    );
  }
}

// ---------------- SETTINGS & ACCESSIBILITY TAB ----------------
class SettingsTab extends StatelessWidget {
  final String serverIp;
  final int serverPort;
  final double fontScale;
  final String selectedInstitutionId;
  final String keeperPhone;
  final String keeperName;
  final String installedVersion;
  final int installedBuildCode;
  final Map<String, dynamic>? serverVersionInfo;
  final Future<Map<String, dynamic>?> Function() onCheckUpdate;
  final VoidCallback onStartUpdate;
  final Function(double) onFontScaleChanged;
  final Function(String, int) onServerConfigChanged;
  final VoidCallback onCall;
  final Future<void> Function() onLogout;

  const SettingsTab({
    super.key,
    required this.serverIp,
    required this.serverPort,
    required this.fontScale,
    required this.selectedInstitutionId,
    required this.keeperPhone,
    required this.keeperName,
    required this.installedVersion,
    required this.installedBuildCode,
    required this.serverVersionInfo,
    required this.onCheckUpdate,
    required this.onStartUpdate,
    required this.onFontScaleChanged,
    required this.onServerConfigChanged,
    required this.onCall,
    required this.onLogout,
  });

  Future<void> _showChangePasswordDialog(BuildContext context) async {
    final curCtrl = TextEditingController();
    final newCtrl = TextEditingController();
    final confCtrl = TextEditingController();
    String? errMsg;
    bool saving = false;

    await showDialog(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setDlgState) => AlertDialog(
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14)),
          title: const Row(
            children: [
              Icon(Icons.lock_reset, color: Color(0xFFEA580C)),
              SizedBox(width: 8),
              Expanded(
                child: Text('Change Chairman Password', style: TextStyle(fontWeight: FontWeight.w900, fontSize: 16, color: Color(0xFF9A3412))),
              ),
            ],
          ),
          content: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                if (errMsg != null) ...[
                  Container(
                    width: double.infinity,
                    padding: const EdgeInsets.all(8),
                    decoration: BoxDecoration(
                      color: const Color(0xFFFEE2E2),
                      borderRadius: BorderRadius.circular(8),
                    ),
                    child: Text(errMsg!, style: const TextStyle(color: Color(0xFF991B1B), fontSize: 12, fontWeight: FontWeight.w700)),
                  ),
                  const SizedBox(height: 10),
                ],
                TextField(
                  controller: curCtrl,
                  obscureText: true,
                  decoration: const InputDecoration(labelText: 'Current Password', border: OutlineInputBorder()),
                ),
                const SizedBox(height: 10),
                TextField(
                  controller: newCtrl,
                  obscureText: true,
                  decoration: const InputDecoration(labelText: 'New Password (min 4 chars)', border: OutlineInputBorder()),
                ),
                const SizedBox(height: 10),
                TextField(
                  controller: confCtrl,
                  obscureText: true,
                  decoration: const InputDecoration(labelText: 'Confirm New Password', border: OutlineInputBorder()),
                ),
              ],
            ),
          ),
          actions: [
            TextButton(
              onPressed: saving ? null : () => Navigator.of(ctx).pop(),
              child: const Text('Cancel'),
            ),
            ElevatedButton(
              style: ElevatedButton.styleFrom(backgroundColor: const Color(0xFFEA580C), foregroundColor: Colors.white),
              onPressed: saving
                  ? null
                  : () async {
                      final cp = curCtrl.text.trim();
                      final np = newCtrl.text.trim();
                      final cf = confCtrl.text.trim();
                      if (cp.isEmpty || np.length < 4) {
                        setDlgState(() => errMsg = 'Enter current password & new password (min 4 chars).');
                        return;
                      }
                      if (np != cf) {
                        setDlgState(() => errMsg = 'New passwords do not match.');
                        return;
                      }
                      if (np == 'Admin*26' || np.toLowerCase() == 'admin') {
                        setDlgState(() => errMsg = 'Please choose a secure password other than the default.');
                        return;
                      }
                      setDlgState(() {
                        saving = true;
                        errMsg = null;
                      });
                      try {
                        final res = await http
                            .post(
                              Uri.parse('http://$serverIp:$serverPort/api/auth/chairman-change-password'),
                              headers: ChairmanSession.headers({'Content-Type': 'application/json'}),
                              body: json.encode({'current_password': cp, 'new_password': np}),
                            )
                            .timeout(const Duration(seconds: 5));
                        final d = json.decode(res.body) as Map<String, dynamic>;
                        if (res.statusCode == 200 && d['success'] == true) {
                          if (ctx.mounted) Navigator.of(ctx).pop();
                          if (context.mounted) {
                            ScaffoldMessenger.of(context).showSnackBar(
                              const SnackBar(
                                backgroundColor: Color(0xFF16A34A),
                                content: Text('✓ Chairman password changed successfully!'),
                              ),
                            );
                          }
                        } else {
                          setDlgState(() {
                            saving = false;
                            errMsg = (d['error'] ?? 'Failed to change password').toString();
                          });
                        }
                      } catch (e) {
                        setDlgState(() {
                          saving = false;
                          errMsg = 'Connection failed: $e';
                        });
                      }
                    },
              child: Text(saving ? 'Saving...' : 'Update Password ➔'),
            ),
          ],
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final ipController = TextEditingController(text: serverIp);
    final portController = TextEditingController(text: serverPort.toString());

    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        // Signed-in Chairman Session Card
        Card(
          color: Colors.white,
          child: Padding(
            padding: const EdgeInsets.all(16),
            child: Column(
              children: [
                Row(
                  children: [
                    CircleAvatar(
                      backgroundColor: const Color(0xFFFFEDD5),
                      child: const Icon(Icons.verified_user, color: Color(0xFFEA580C)),
                    ),
                    const SizedBox(width: 12),
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            ChairmanSession.fullName.isNotEmpty ? ChairmanSession.fullName : 'Chairman Account',
                            style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 15, color: Color(0xFF0F172A)),
                          ),
                          Text(
                            '@${ChairmanSession.username} • ${ChairmanSession.role.toUpperCase()} (Signed In)',
                            style: const TextStyle(fontSize: 11.5, color: Color(0xFFC2410C), fontWeight: FontWeight.w700),
                          ),
                        ],
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 12),
                Row(
                  children: [
                    Expanded(
                      child: OutlinedButton.icon(
                        style: OutlinedButton.styleFrom(
                          foregroundColor: const Color(0xFFC2410C),
                          side: const BorderSide(color: Color(0xFFFDBA74)),
                        ),
                        onPressed: () => _showChangePasswordDialog(context),
                        icon: const Icon(Icons.lock_reset, size: 18),
                        label: const Text('Change Password', style: TextStyle(fontWeight: FontWeight.w800, fontSize: 12)),
                      ),
                    ),
                    const SizedBox(width: 8),
                    Expanded(
                      child: OutlinedButton.icon(
                        style: OutlinedButton.styleFrom(
                          foregroundColor: const Color(0xFFB91C1C),
                          side: const BorderSide(color: Color(0xFFFECACA)),
                        ),
                        onPressed: () async => await onLogout(),
                        icon: const Icon(Icons.logout, size: 18),
                        label: const Text('Sign Out', style: TextStyle(fontWeight: FontWeight.w800, fontSize: 12)),
                      ),
                    ),
                  ],
                ),
              ],
            ),
          ),
        ),
        const SizedBox(height: 14),

        // Elderly Font Size Adjuster Card
        Card(
          color: Colors.white,
          child: Padding(
            padding: const EdgeInsets.all(16),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Text(
                  'Chairman Reading Accessibility (Font Size)',
                  style: TextStyle(fontWeight: FontWeight.bold, fontSize: 16, color: Color(0xFFC2410C)),
                ),
                const SizedBox(height: 6),
                const Text(
                  'Adjust text size for easy and clear reading on your mobile device.',
                  style: TextStyle(fontSize: 12, color: Color(0xFF64748B)),
                ),
                const SizedBox(height: 12),
                Row(
                  children: [
                    Expanded(
                      child: ElevatedButton(
                        style: ElevatedButton.styleFrom(
                          backgroundColor: fontScale <= 1.05 ? const Color(0xFF9A3412) : Colors.grey.shade200,
                          foregroundColor: fontScale <= 1.05 ? Colors.white : Colors.black,
                        ),
                        onPressed: () => onFontScaleChanged(1.0),
                        child: const Text('Normal'),
                      ),
                    ),
                    const SizedBox(width: 8),
                    Expanded(
                      child: ElevatedButton(
                        style: ElevatedButton.styleFrom(
                          backgroundColor: fontScale > 1.05 && fontScale < 1.35 ? const Color(0xFF9A3412) : Colors.grey.shade200,
                          foregroundColor: fontScale > 1.05 && fontScale < 1.35 ? Colors.white : Colors.black,
                        ),
                        onPressed: () => onFontScaleChanged(1.2),
                        child: const Text('Large'),
                      ),
                    ),
                    const SizedBox(width: 8),
                    Expanded(
                      child: ElevatedButton(
                        style: ElevatedButton.styleFrom(
                          backgroundColor: fontScale >= 1.35 ? const Color(0xFF9A3412) : Colors.grey.shade200,
                          foregroundColor: fontScale >= 1.35 ? Colors.white : Colors.black,
                        ),
                        onPressed: () => onFontScaleChanged(1.45),
                        child: const Text('Extra'),
                      ),
                    ),
                  ],
                ),
              ],
            ),
          ),
        ),
        const SizedBox(height: 14),

        // Hotline Card (Only shown when an individual institute is selected)
        if (selectedInstitutionId != 'all') ...[
          Card(
            color: Colors.white,
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const Text('Assigned Store Keeper Hotline', style: TextStyle(fontWeight: FontWeight.bold, fontSize: 16, color: Color(0xFFC2410C))),
                  const SizedBox(height: 6),
                  Text(
                    keeperPhone.trim().isNotEmpty
                        ? '$keeperName: $keeperPhone'
                        : '${keeperName.isNotEmpty ? keeperName : 'Store Keeper'}: No phone assigned',
                    style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 15, color: Color(0xFF9A3412)),
                  ),
                  if (keeperPhone.trim().isNotEmpty) ...[
                    const SizedBox(height: 10),
                    ElevatedButton.icon(
                      style: ElevatedButton.styleFrom(
                        backgroundColor: const Color(0xFF16A34A),
                        foregroundColor: Colors.white,
                        minimumSize: const Size.fromHeight(45),
                      ),
                      icon: const Icon(Icons.phone),
                      label: const Text('Call Store Keeper Directly'),
                      onPressed: onCall,
                    ),
                  ],
                ],
              ),
            ),
          ),
          const SizedBox(height: 14),
        ],

        // Server Configuration Card
        Card(
          color: Colors.white,
          child: Padding(
            padding: const EdgeInsets.all(16),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Text('Server LAN Connection', style: TextStyle(fontWeight: FontWeight.bold, fontSize: 16, color: Color(0xFFC2410C))),
                const SizedBox(height: 10),
                TextField(
                  controller: ipController,
                  decoration: const InputDecoration(labelText: 'Desktop IP Address', border: OutlineInputBorder()),
                ),
                const SizedBox(height: 10),
                TextField(
                  controller: portController,
                  keyboardType: TextInputType.number,
                  decoration: const InputDecoration(labelText: 'Port (Default 5050)', border: OutlineInputBorder()),
                ),
                const SizedBox(height: 12),
                ElevatedButton.icon(
                  style: ElevatedButton.styleFrom(
                    backgroundColor: const Color(0xFFC2410C),
                    foregroundColor: Colors.white,
                    minimumSize: const Size.fromHeight(45),
                  ),
                  icon: const Icon(Icons.save),
                  label: const Text('Save & Reconnect'),
                  onPressed: () {
                    final ip = ipController.text.trim();
                    final port = int.tryParse(portController.text.trim()) ?? 5050;
                    onServerConfigChanged(ip, port);
                    ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('Server connection updated!')));
                  },
                ),
              ],
            ),
          ),
        ),
        const SizedBox(height: 14),

        // Update & Download Center Card
        Builder(
          builder: (context) {
            final serverVer = serverVersionInfo?['latest_version']?.toString() ?? installedVersion;
            final serverBuild = (serverVersionInfo?['build_code'] as num?)?.toInt() ?? installedBuildCode;
            final hasUpdate = (serverVersionInfo?['update_available'] == true) || (serverBuild > installedBuildCode);

            return Card(
              color: Colors.white,
              shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
              child: Padding(
                padding: const EdgeInsets.all(16),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      children: [
                        Container(
                          padding: const EdgeInsets.all(8),
                          decoration: BoxDecoration(
                            color: const Color(0xFFFFF7ED),
                            borderRadius: BorderRadius.circular(8),
                          ),
                          child: const Icon(Icons.system_update_alt, color: Color(0xFFEA580C), size: 22),
                        ),
                        const SizedBox(width: 10),
                        const Expanded(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text('Update & Download Center', style: TextStyle(fontWeight: FontWeight.bold, fontSize: 16, color: Color(0xFFC2410C))),
                              Text('Auto-detects new versions & installs in-app', style: TextStyle(fontSize: 11, color: Color(0xFF64748B))),
                            ],
                          ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 14),

                    Container(
                      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
                      decoration: BoxDecoration(
                        color: hasUpdate ? const Color(0xFFFEF3C7) : const Color(0xFFF0FDF4),
                        borderRadius: BorderRadius.circular(8),
                        border: Border.all(color: hasUpdate ? const Color(0xFFF59E0B) : const Color(0xFF86EFAC), width: 1.5),
                      ),
                      child: Row(
                        children: [
                          Icon(
                            hasUpdate ? Icons.new_releases_rounded : Icons.check_circle,
                            color: hasUpdate ? const Color(0xFFD97706) : const Color(0xFF16A34A),
                            size: 22,
                          ),
                          const SizedBox(width: 10),
                          Expanded(
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Text(
                                  hasUpdate ? 'New Update Ready: v$serverVer' : 'App is Up to Date',
                                  style: TextStyle(
                                    fontWeight: FontWeight.w900,
                                    fontSize: 13,
                                    color: hasUpdate ? const Color(0xFF92400E) : const Color(0xFF15803D),
                                  ),
                                ),
                                Text(
                                  'Installed: v$installedVersion (Build $installedBuildCode) • Server: v$serverVer',
                                  style: TextStyle(
                                    fontSize: 11,
                                    color: hasUpdate ? const Color(0xFFB45309) : const Color(0xFF166534),
                                    fontWeight: FontWeight.w600,
                                  ),
                                ),
                              ],
                            ),
                          ),
                          Chip(
                            label: Text(hasUpdate ? 'UPDATE' : 'LATEST', style: const TextStyle(color: Colors.white, fontSize: 10, fontWeight: FontWeight.w900)),
                            backgroundColor: hasUpdate ? const Color(0xFFD97706) : const Color(0xFF16A34A),
                            padding: EdgeInsets.zero,
                            materialTapTargetSize: MaterialTapTargetSize.shrinkWrap,
                          ),
                        ],
                      ),
                    ),
                    const SizedBox(height: 12),

                    Container(
                      padding: const EdgeInsets.all(12),
                      decoration: BoxDecoration(
                        color: const Color(0xFFF8FAFC),
                        borderRadius: BorderRadius.circular(8),
                        border: Border.all(color: const Color(0xFFE2E8F0)),
                      ),
                      child: Column(
                        children: [
                          Row(
                            mainAxisAlignment: MainAxisAlignment.spaceBetween,
                            children: [
                              const Text('Installed Version:', style: TextStyle(fontSize: 12, color: Color(0xFF64748B), fontWeight: FontWeight.w600)),
                              Text('v$installedVersion (Build $installedBuildCode)', style: const TextStyle(fontSize: 12, fontWeight: FontWeight.bold, color: Color(0xFF0F172A))),
                            ],
                          ),
                          const SizedBox(height: 6),
                          Row(
                            mainAxisAlignment: MainAxisAlignment.spaceBetween,
                            children: [
                              const Text('Server APK Channel:', style: TextStyle(fontSize: 12, color: Color(0xFF64748B), fontWeight: FontWeight.w600)),
                              Text('http://$serverIp:$serverPort', style: const TextStyle(fontSize: 11, fontWeight: FontWeight.bold, color: Color(0xFF9A3412))),
                            ],
                          ),
                          const SizedBox(height: 6),
                          const Row(
                            mainAxisAlignment: MainAxisAlignment.spaceBetween,
                            children: [
                              Text('Real-Time Data Feed:', style: TextStyle(fontSize: 12, color: Color(0xFF64748B), fontWeight: FontWeight.w600)),
                              Text('● Every 1s (Silent Background)', style: TextStyle(fontSize: 11, fontWeight: FontWeight.w900, color: Color(0xFF16A34A))),
                            ],
                          ),
                        ],
                      ),
                    ),
                    const SizedBox(height: 14),

                    Row(
                      children: [
                        Expanded(
                          flex: 3,
                          child: ElevatedButton.icon(
                            style: ElevatedButton.styleFrom(
                              backgroundColor: const Color(0xFFEA580C),
                              foregroundColor: Colors.white,
                              padding: const EdgeInsets.symmetric(vertical: 12),
                              shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(8)),
                            ),
                            icon: const Icon(Icons.download_rounded, size: 18),
                            label: Text(hasUpdate ? 'Update & Install Now' : 'Re-Install APK', style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 13)),
                            onPressed: onStartUpdate,
                          ),
                        ),
                        const SizedBox(width: 8),
                        Expanded(
                          flex: 2,
                          child: OutlinedButton.icon(
                            style: OutlinedButton.styleFrom(
                              foregroundColor: const Color(0xFFC2410C),
                              padding: const EdgeInsets.symmetric(vertical: 12),
                              side: const BorderSide(color: Color(0xFFCBD5E1)),
                              shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(8)),
                            ),
                            icon: const Icon(Icons.refresh, size: 16),
                            label: const Text('Check', style: TextStyle(fontWeight: FontWeight.bold, fontSize: 13)),
                            onPressed: () async {
                              final info = await onCheckUpdate();
                              if (!context.mounted) return;
                              if (info == null) {
                                ScaffoldMessenger.of(context).showSnackBar(
                                  const SnackBar(content: Text('Could not reach server to check updates.')),
                                );
                              } else {
                                final srvCode = (info['build_code'] as num?)?.toInt() ?? installedBuildCode;
                                final srvVer = info['latest_version'] ?? installedVersion;
                                final upd = info['update_available'] == true || srvCode > installedBuildCode;
                                if (!upd) {
                                  ScaffoldMessenger.of(context).showSnackBar(
                                    SnackBar(
                                      backgroundColor: const Color(0xFF16A34A),
                                      content: Text('✓ Verified: You are UP TO DATE (v$installedVersion)!'),
                                    ),
                                  );
                                } else {
                                  ScaffoldMessenger.of(context).showSnackBar(
                                    SnackBar(
                                      backgroundColor: const Color(0xFFEA580C),
                                      content: Text('New update v$srvVer found — starting updater...'),
                                    ),
                                  );
                                }
                              }
                            },
                          ),
                        ),
                      ],
                    ),
                  ],
                ),
              ),
            );
          },
        ),
      ],
    );
  }
}

// ---------------- STOCK ITEMS DETAIL PAGE (CLICK FROM ALERTS) ----------------
class StockItemsDetailPage extends StatefulWidget {
  final String baseUrl;
  final String title;
  final String filter; // 'OUT' or 'LOW'
  final bool isDanger;
  final String selectedInstitutionId;

  const StockItemsDetailPage({
    super.key,
    required this.baseUrl,
    required this.title,
    required this.filter,
    required this.isDanger,
    this.selectedInstitutionId = 'all',
  });

  @override
  State<StockItemsDetailPage> createState() => _StockItemsDetailPageState();
}

class _StockItemsDetailPageState extends State<StockItemsDetailPage> {
  List<dynamic> _items = [];
  bool _loading = true;
  String? _error;

  @override
  void initState() {
    super.initState();
    _fetch();
  }

  Future<void> _fetch() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final instParam = widget.selectedInstitutionId != 'all' ? '&institution_id=${widget.selectedInstitutionId}' : '';
      final res = await ChairmanSession.get(Uri.parse('${widget.baseUrl}/api/inventory?filter=${widget.filter}$instParam'), timeout: const Duration(seconds: 5));
      if (res.statusCode == 200) {
        final data = json.decode(res.body);
        setState(() {
          _items = data['items'] ?? [];
          _loading = false;
        });
      } else {
        setState(() {
          _error = 'Failed to load: HTTP ${res.statusCode}';
          _loading = false;
        });
      }
    } catch (e) {
      setState(() {
        _error = 'Network connection error: $e';
        _loading = false;
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    final bannerBg = widget.isDanger ? const Color(0xFFFEE2E2) : const Color(0xFFFEF3C7);
    final bannerBorder = widget.isDanger ? const Color(0xFFB91C1C) : const Color(0xFFB45309);
    final bannerText = widget.isDanger ? const Color(0xFF991B1B) : const Color(0xFF92400E);

    return Scaffold(
      appBar: AppBar(
        title: Text(widget.title, style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 16)),
        actions: [
          IconButton(
            icon: const Icon(Icons.refresh),
            onPressed: _fetch,
            tooltip: 'Refresh',
          ),
        ],
      ),
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : _error != null
              ? Center(
                  child: Padding(
                    padding: const EdgeInsets.all(20.0),
                    child: Column(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        const Icon(Icons.error_outline, size: 50, color: Colors.red),
                        const SizedBox(height: 10),
                        Text(_error!, textAlign: TextAlign.center),
                        const SizedBox(height: 12),
                        ElevatedButton(onPressed: _fetch, child: const Text('Retry')),
                      ],
                    ),
                  ),
                )
              : Column(
                  children: [
                    Container(
                      width: double.infinity,
                      padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
                      decoration: BoxDecoration(
                        color: bannerBg,
                        border: Border(bottom: BorderSide(color: bannerBorder, width: 1.5)),
                      ),
                      child: Row(
                        children: [
                          Icon(widget.isDanger ? Icons.warning_amber_rounded : Icons.info_outline, color: bannerBorder, size: 24),
                          const SizedBox(width: 10),
                          Expanded(
                            child: Text(
                              widget.isDanger
                                  ? '${_items.length} Product(s) Completely Out of Stock'
                                  : '${_items.length} Product(s) Below Minimum Alert Threshold',
                              style: TextStyle(fontWeight: FontWeight.w900, color: bannerText, fontSize: 13),
                            ),
                          ),
                        ],
                      ),
                    ),
                    Expanded(
                      child: _items.isEmpty
                          ? const Center(
                              child: Text(
                                '✅ No items in this category right now.',
                                style: TextStyle(fontWeight: FontWeight.bold, color: Color(0xFF16A34A), fontSize: 16),
                              ),
                            )
                          : ListView.builder(
                              padding: const EdgeInsets.all(12),
                              itemCount: _items.length,
                              itemBuilder: (context, idx) {
                                final it = _items[idx];
                                final stock = it['stock_quantity'] ?? 0;
                                final minAlert = it['min_alert_stock'] ?? 0;
                                final isZero = stock <= 0;

                                return Card(
                                  margin: const EdgeInsets.only(bottom: 10),
                                  elevation: 2,
                                  shape: RoundedRectangleBorder(
                                    borderRadius: BorderRadius.circular(12),
                                    side: BorderSide(
                                      color: isZero ? const Color(0xFFEF4444) : const Color(0xFFF59E0B),
                                      width: 1.5,
                                    ),
                                  ),
                                  child: Padding(
                                    padding: const EdgeInsets.all(14.0),
                                    child: Column(
                                      crossAxisAlignment: CrossAxisAlignment.start,
                                      children: [
                                        Row(
                                          mainAxisAlignment: MainAxisAlignment.spaceBetween,
                                          children: [
                                            Container(
                                              padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                                              decoration: BoxDecoration(
                                                color: const Color(0xFFFAF9F7),
                                                borderRadius: BorderRadius.circular(6),
                                              ),
                                              child: Text(
                                                it['item_code'] ?? 'CODE',
                                                style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 11, color: Color(0xFF475569), fontFamily: 'monospace'),
                                              ),
                                            ),
                                            Container(
                                              padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                                              decoration: BoxDecoration(
                                                color: isZero ? const Color(0xFFFEE2E2) : const Color(0xFFFEF3C7),
                                                borderRadius: BorderRadius.circular(6),
                                              ),
                                              child: Text(
                                                isZero ? '⚠️ OUT OF STOCK' : '⚡ LOW STOCK',
                                                style: TextStyle(
                                                  fontWeight: FontWeight.w900,
                                                  fontSize: 11,
                                                  color: isZero ? const Color(0xFFB91C1C) : const Color(0xFFB45309),
                                                ),
                                              ),
                                            ),
                                          ],
                                        ),
                                        const SizedBox(height: 8),
                                        Text(
                                          it['name'] ?? 'Item Name',
                                          style: const TextStyle(fontWeight: FontWeight.w900, fontSize: 16, color: Color(0xFF0F172A)),
                                        ),
                                        const SizedBox(height: 4),
                                        Text(
                                          'Category: ${it['category']} • Unit: ${it['unit']}',
                                          style: const TextStyle(fontSize: 12, color: Color(0xFF64748B), fontWeight: FontWeight.w600),
                                        ),
                                        const Divider(height: 18),
                                        Row(
                                          mainAxisAlignment: MainAxisAlignment.spaceBetween,
                                          children: [
                                            Column(
                                              crossAxisAlignment: CrossAxisAlignment.start,
                                              children: [
                                                const Text('Current Stock', style: TextStyle(fontSize: 11, color: Color(0xFF64748B))),
                                                Text(
                                                  '$stock ${it['unit']}',
                                                  style: TextStyle(
                                                    fontWeight: FontWeight.w900,
                                                    fontSize: 18,
                                                    color: isZero ? const Color(0xFFDC2626) : const Color(0xFFD97706),
                                                  ),
                                                ),
                                              ],
                                            ),
                                            Column(
                                              crossAxisAlignment: CrossAxisAlignment.start,
                                              children: [
                                                const Text('Min Alert Level', style: TextStyle(fontSize: 11, color: Color(0xFF64748B))),
                                                Text('$minAlert ${it['unit']}', style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 16, color: Color(0xFF334155))),
                                              ],
                                            ),
                                            Column(
                                              crossAxisAlignment: CrossAxisAlignment.end,
                                              children: [
                                                const Text('Unit Price', style: TextStyle(fontSize: 11, color: Color(0xFF64748B))),
                                                Text('₹${it['unit_price']}', style: const TextStyle(fontWeight: FontWeight.w900, fontSize: 16, color: Color(0xFFEA580C))),
                                              ],
                                            ),
                                          ],
                                        ),
                                      ],
                                    ),
                                  ),
                                );
                              },
                            ),
                    ),
                  ],
                ),
    );
  }
}
