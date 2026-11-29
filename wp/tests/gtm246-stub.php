<?php
// Minimal WordPress stand-in for test_gtm246_n8n.py: state in a JSON file (GTM246_DB).
// `php gtm246-stub.php <home_url>` runs the change once and prints the log as JSON.
define('ABSPATH', '/');
define('WP_CONTENT_DIR', getenv('GTM246_CONTENT'));
define('ROSMAROPS_GTM246_DRAFTS', getenv('GTM246_DRAFTS'));
$GLOBALS['db'] = json_decode(file_get_contents(getenv('GTM246_DB')), true);
function db_save() { file_put_contents(getenv('GTM246_DB'), json_encode($GLOBALS['db'], JSON_PRETTY_PRINT | JSON_UNESCAPED_UNICODE)); }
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
	foreach (db()['posts'] as $p) {
		if ($p['post_name'] !== $q['name'] || !in_array($p['post_type'], (array) $q['post_type'], true) || !in_array($p['post_status'], (array) $q['post_status'], true)) continue;
		$out[] = (object) $p;
	}
	return array_slice($out, 0, $q['numberposts']);
}
function update_post_meta(...$a) { throw new Exception('no meta may be written'); }
function clean_post_cache($id) { $db = &db(); $db['cleaned'][] = $id; }
function wp_update_post(...$a) { throw new Exception('wp_update_post must not be used'); }
class StubWpdb {
	public $posts = 'wp_posts';
	public function update($table, $data, $where) {
		if ($table !== 'wp_posts' || array_keys($data) !== ['post_content'] || array_keys($where) !== ['ID']) throw new Exception('unexpected write');
		$db = &db(); foreach ($db['posts'] as &$p) { if ($p['ID'] === $where['ID']) { $p = array_merge($p, $data); return 1; } }
		return 0;
	}
}
$GLOBALS['wpdb'] = new StubWpdb();
require __DIR__ . '/../mu-plugins/rosmarops-gtm246-n8n.php';
$GLOBALS['home'] = $argv[1];
$log = rosmarops_gtm246_run();
db_save();
echo json_encode($log, JSON_UNESCAPED_UNICODE);
