import 'package:flutter_test/flutter_test.dart';
import 'package:crosop_detective/main.dart';

void main() {
  testWidgets('App loads smoke test', (WidgetTester tester) async {
    await tester.pumpWidget(const CrosopDetectiveApp());
    expect(find.text('CROSOP DETECTIVE'), findsOneWidget);
  });
}
