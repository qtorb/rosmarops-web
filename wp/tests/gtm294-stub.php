<?php
// Minimal WordPress stand-in for test_gtm294_estadisticas.py: state in a JSON file (GTM294_DB).
// `php gtm294-stub.php <home_url>` runs the change once and prints the log as JSON.
define('ABSPATH', '/');
define('OBJECT', 'OBJECT');
define('WP_CONTENT_DIR', getenv('GTM294_CONTENT'));
$GLOBALS['db'] = json_decode(file_get_contents(getenv('GTM294_DB')), true);
function db_save() { file_put_contents(getenv('GTM294_DB'), json_encode($GLOBALS['db'], JSON_PRETTY_PRINT | JSON_UNESCAPED_UNICODE)); }
function &db() { return $GLOBALS['db']; }
function add_action(...$a) {}
function wp_doing_ajax() { return false; }
function wp_doing_cron() { return false; }
function home_url() { return $GLOBALS['home']; }
function current_time($t) { return '2026-12-16 08:00:00'; }
function get_gmt_from_date($d) { return '2026-12-16 07:00:00'; }
function get_option($k, $d = false) { return db()['options'][$k] ?? $d; }
function add_option($k, $v, $x = '', $a = true) { $db = &db(); if (array_key_exists($k, $db['options'])) return false; $db['options'][$k] = $v; return true; }
function update_option($k, $v, $a = null) { $db = &db(); $db['options'][$k] = $v; return true; }
function delete_option($k) { $db = &db(); unset($db['options'][$k]); return true; }
function get_post($id) { foreach (db()['posts'] as $p) { if ($p['ID'] === $id) return (object) $p; } return null; }
function get_posts($q) {
	$out = [];
	foreach (db()['posts'] as $p) {
		if ($p['post_name'] !== $q['name'] || !in_array($p['post_type'], (array) $q['post_type'], true) || !in_array($p['post_status'], (array) $q['post_status'], true)) continue;
		$out[] = (object) $p;
	}
	return array_slice($out, 0, $q['numberposts']);
}
function get_page_by_path($path, $o, $type) { foreach (db()['posts'] as $p) { if (($p['path'] ?? null) === $path && $p['post_type'] === $type) return (object) $p; } return null; }
function get_post_meta($id, $k, $single) { return db()['meta'][(string) $id][$k] ?? ''; }
function update_post_meta($id, $k, $v) { $db = &db(); $db['meta'][(string) $id][$k] = $v; return true; }
function clean_post_cache($id) { $db = &db(); $db['cleaned'][] = $id; }
function wp_update_post(...$a) { throw new Exception('wp_update_post must not be used'); }
class StubWpdb {
	public $posts = 'wp_posts';
	public function update($table, $data, $where) {
		$allowed = ['post_content', 'post_excerpt', 'post_modified', 'post_modified_gmt'];
		if ($table !== 'wp_posts' || array_diff(array_keys($data), $allowed) || array_keys($where) !== ['ID']) throw new Exception('unexpected write');
		$db = &db(); foreach ($db['posts'] as &$p) { if ($p['ID'] === $where['ID']) { $p = array_merge($p, $data); return 1; } }
		return 0;
	}
}
$GLOBALS['wpdb'] = new StubWpdb();
require __DIR__ . '/../mu-plugins/rosmarops-gtm181-promesa.php';  // only for its policy and dated line, as they were written
require __DIR__ . '/../mu-plugins/rosmarops-gtm294-estadisticas.php';
$GLOBALS['home'] = $argv[1];
if (($argv[2] ?? '') === 'fixture') {
	// prints what GTM-181 wrote in WordPress, so the test builds its posts from it
	echo json_encode(['line' => ['en' => rosmarops_gtm181_line('en'), 'es' => rosmarops_gtm181_line('es'), 'ca' => rosmarops_gtm181_line('ca')],
		'policy' => ['en' => rosmarops_gtm181_policy('en')[1], 'es' => rosmarops_gtm181_policy('es')[1], 'ca' => rosmarops_gtm181_policy('ca')[1]]], JSON_UNESCAPED_UNICODE);
	exit;
}
$log = rosmarops_gtm294_run();
db_save();
echo json_encode($log, JSON_UNESCAPED_UNICODE);
