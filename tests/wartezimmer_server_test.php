<?php
declare(strict_types=1);

// Nur synthetische GDTs in einem temporaeren Share, keine echten HTTP-Aufrufe.
// Aufruf: php tests/wartezimmer_server_test.php
$source = file_get_contents(__DIR__ . '/../wartezimmer-server.php');
$checks = 0;
function check(bool $ok, string $message): void {
    global $checks;
    $checks++;
    if (!$ok) throw new RuntimeException($message);
}
function field(string $id, string $value): string {
    return sprintf('%03d', strlen($value) + 9) . $id . $value . "\r\n";
}
function request_gdt(string $first, string $last): string {
    return field('8000', '6302') . field('3000', 'TEST-001')
        . field('3101', $last) . field('3102', $first) . field('3103', '01011980');
}
function remove_tree(string $path): void {
    if (is_dir($path) && !is_link($path)) {
        foreach (scandir($path) as $name) {
            if ($name !== '.' && $name !== '..') remove_tree($path . '/' . $name);
        }
        rmdir($path);
    } elseif (file_exists($path) || is_link($path)) {
        unlink($path);
    }
}
function call_server(string $server, string $method = 'GET'): array {
    $runner = '$_SERVER["REQUEST_METHOD"] = $argv[2]; '
        . 'register_shutdown_function(function () { fwrite(STDERR, "HTTP:" . http_response_code()); }); '
        . 'require $argv[1];';
    $process = proc_open([PHP_BINARY, '-r', $runner, $server, $method],
        [['pipe', 'r'], ['pipe', 'w'], ['pipe', 'w']], $pipes);
    check(is_resource($process), 'PHP-Prozess starten');
    fclose($pipes[0]);
    $body = stream_get_contents($pipes[1]); fclose($pipes[1]);
    $errors = stream_get_contents($pipes[2]); fclose($pipes[2]);
    check(proc_close($process) === 0, 'PHP-Prozess fehlerfrei: ' . $errors);
    check(preg_match('/^HTTP:(\d+)$/', $errors, $match) === 1, 'Keine zusaetzlichen Ausgaben: ' . $errors);
    return ['code' => (int)$match[1], 'body' => $body, 'json' => json_decode($body, true)];
}

// Nur die unveraenderten Funktionen laden, niemals den produktiven GET-Pfad.
$start = strpos($source, 'function finish_empty(');
$end = strpos($source, "\n\$requestMethod");
check($start !== false && $end !== false && $end > $start, 'Funktionsgrenzen vorhanden');
eval(substr($source, $start, $end - $start));
check(function_exists('iconv'), 'iconv fuer GDT-Konvertierung verfuegbar');

foreach (['CP437', 'UTF-8'] as $encoding) {
    foreach ([
        ['Jörg', 'Müller', 'Joerg', 'Mueller'],
        ['Käthe', 'Groß', 'Kaethe', 'Gross'],
        ['ÄÖÜäöüß', 'Test', 'AeOeUeaeoeuess', 'Test'],
        ['Thomas', 'Kienzle', 'Thomas', 'Kienzle'],
    ] as [$first, $last, $expectedFirst, $expectedLast]) {
        $gdt = request_gdt(iconv('UTF-8', $encoding, $first), iconv('UTF-8', $encoding, $last));
        check(parse_patient_name($gdt) === [$expectedFirst, $expectedLast],
            $encoding . ': ' . $first . ' ' . $last . ' korrekt umsetzen');
    }
}
check(parse_patient_name('') === ['', ''], 'Leere GDT bleibt leer');
check(parse_patient_name(request_gdt('  Joerg  ', ' Mueller ')) === ['Joerg', 'Mueller'], 'Rand-Leerzeichen entfernen');
check(shorten_name_part('Mueller', true, 2, true) === 'Mu.', 'Zwei Stellen mit Punkt');
check(shorten_name_part('Mueller', true, 2, false) === 'Mu', 'Zwei Stellen ohne Punkt');
check(shorten_name_part('Mueller', false, 2, true) === 'Mueller', 'Keine Kuerzung, kein Punkt');
check(shorten_name_part('Hans-Joerg', true, 5, false) === 'HansJ', 'Bindestrich bei Kuerzung auslassen');
check(shorten_name_part('', true, 1, true) === '', 'Leerer Name ohne Punkt');

$base = sys_get_temp_dir() . '/wartezimmer-server-test-' . bin2hex(random_bytes(6));
mkdir($base, 0700);
try {
    mkdir($base . '/gdt', 0700);
    $config = ['share_dir' => $base . '/gdt', 'lock_file' => $base . '/lock',
        'shorten_first_name' => false, 'shorten_last_name' => false];
    $configPath = $base . '/config.php';
    $serverPath = $base . '/server.php';
    $testSource = str_replace("'/etc/fragebogenpi/wartezimmer-config.php'", var_export($configPath, true), $source, $replacements);
    check($replacements === 1, 'Nur Konfigurationspfad auf isoliertes Testverzeichnis umleiten');
    file_put_contents($serverPath, $testSource);
    file_put_contents($configPath, '<?php return ' . var_export($config, true) . ';');
    $old = $base . '/gdt/Wartezimmer_2.gdt';
    $new = $base . '/gdt/Wartezimmer_1.gdt';
    file_put_contents($old, request_gdt("J\x94rg", "M\x81ller"));
    file_put_contents($new, request_gdt('Käthe', 'Groß'));
    touch($old, 1000); touch($new, 2000);

    check(call_server($serverPath, 'HEAD')['code'] === 204, 'HEAD bleibt nicht konsumierend');
    check(call_server($serverPath, 'POST')['code'] === 405, 'POST bleibt abgelehnt');
    check(file_exists($old) && file_exists($new), 'HEAD/POST loeschen keine GDT');
    $response = call_server($serverPath);
    check($response['code'] === 200 && $response['json'] === [
        'display_text' => 'Joerg Mueller', 'target' => 'Wartezimmer 2'], 'Nur Anzeigedaten der aeltesten GDT ausgeben');
    check(!file_exists($old) && file_exists($new), 'Nur ausgegebene GDT sofort loeschen');
    $response = call_server($serverPath);
    check($response['code'] === 200 && $response['json'] === [
        'display_text' => 'Kaethe Gross', 'target' => 'Wartezimmer 1'], 'Zweite GDT erst bei naechstem Aufruf');
    check(!file_exists($new), 'Zweite GDT geloescht');
    $response = call_server($serverPath);
    check($response['code'] === 204 && $response['body'] === '', 'Leerer Share ohne Nutzdaten');

    foreach ([[true, true, 'J. Mu.'], [false, true, 'Joerg Mu.'], [true, false, 'J. Mueller']] as [$first, $last, $display]) {
        $config['shorten_first_name'] = $first;
        $config['shorten_last_name'] = $last;
        file_put_contents($configPath, '<?php return ' . var_export($config, true) . ';');
        file_put_contents($new, request_gdt("J\x94rg", "M\x81ller"));
        $response = call_server($serverPath);
        check($response['code'] === 200 && $response['json'] === [
            'display_text' => $display, 'target' => 'Wartezimmer 1'], 'Namenskuerzung unabhaengig: ' . $display);
    }
    echo "OK: {$checks} Pruefungen (CP437/UTF-8, Umlaute, Namenskuerzung, HEAD, Reihenfolge und Loeschung).\n";
} finally {
    remove_tree($base);
}
