<?php
// Minimal WordPress stand-in for test_gtm_auto_mode.py: state in a JSON file (GTMAUTO_DB).
// `php gtmauto-stub.php <home_url>` runs the change once and prints the log as JSON.
define('ABSPATH', '/');
define('WP_CONTENT_DIR', getenv('GTMAUTO_CONTENT'));
$GLOBALS['db'] = json_decode(file_get_contents(getenv('GTMAUTO_DB')), true);
function db_save() { file_put_contents(getenv('GTMAUTO_DB'), json_encode($GLOBALS['db'], JSON_PRETTY_PRINT | JSON_UNESCAPED_UNICODE)); }
function &db() { return $GLOBALS['db']; }
function add_action(...$a) {}
function wp_doing_ajax() { return false; }
function wp_doing_cron() { return false; }
function home_url() { return $GLOBALS['home']; }
function get_option($k, $d = false) { return db()['options'][$k] ?? $d; }
function add_option($k, $v, $x = '', $a = true) { $db = &db(); if (array_key_exists($k, $db['options'])) return false; $db['options'][$k] = $v; return true; }
function update_option($k, $v, $a = null) { $db = &db(); $db['options'][$k] = $v; return true; }
function delete_option($k) { $db = &db(); unset($db['options'][$k]); return true; }
function get_posts($q) {
	$out = [];
	$types = (array) $q['post_type'];
	foreach (db()['posts'] as $p) {
		if ($p['post_name'] === $q['name'] && in_array($p['post_type'], $types, true) && in_array($p['post_status'], (array) $q['post_status'], true)) $out[] = (object) $p;
	}
	return array_slice($out, 0, $q['numberposts']);
}
function add_post_meta($id, $k, $v) { $db = &db(); $db['post_meta'][$id][$k][] = $v; return true; }
function update_post_meta($id, $k, $v) { $db = &db(); $db['post_meta'][$id][$k] = $v; return true; }
function get_post_meta($id, $k, $single = false) { return db()['post_meta'][$id][$k] ?? ''; }
function current_time($t, $gmt = false) { return '2026-12-30 10:00:00'; }
function esc_html($s) { return htmlspecialchars((string) $s, ENT_QUOTES, 'UTF-8'); }
function clean_post_cache($id) { $db = &db(); $db['cleaned'][] = $id; }
function wp_update_post(...$a) { throw new Exception('wp_update_post must not be used'); }
class StubWpdb {
	public $posts = 'wp_posts';
	public function update($table, $data, $where) {
		if ($table !== 'wp_posts' || array_keys($data) !== ['post_title', 'post_content', 'post_modified', 'post_modified_gmt'] || array_keys($where) !== ['ID']) throw new Exception('only title, content and modified by ID');
		$db = &db(); foreach ($db['posts'] as &$p) { if ($p['ID'] === $where['ID']) { $p = array_merge($p, $data); return 1; } }
		return 0;
	}
}
$GLOBALS['wpdb'] = new StubWpdb();
require __DIR__ . '/../mu-plugins/rosmarops-gtm-auto-mode.php';
$GLOBALS['home'] = $argv[1];
$log = rosmarops_gtmauto_run();
db_save();
echo json_encode($log, JSON_UNESCAPED_UNICODE);
