<?php
/**
 * Plugin Name: RosmarOps downloads and visits
 * Description: Download counter (GTM-18; os added by the 2026-10-29 direct-download decision). /download, /es/descargar and /ca/descarregar add one to an aggregate count (UTC day, source page, language, os), and one to the hourly download total (GTM-186) and redirect to GitHub: to the file for ?os=windows|mac-arm|mac-intel|linux-amd64|linux-arm64 (Linux added by GTM-83), to the Microsoft Store listing for ?os=store (GTM-135), otherwise to the latest release. Stores no IP address, cookie, user agent or referrer; requests with the WordPress session cookie (the team, signed in) are not counted (GTM-111), nor requests from robots, by the same user-agent list as visits (GTM-118; the user agent is looked at, never stored). Public read-only totals at /wp-json/rosmarops/v1/downloads. Versioned in qtorb/rosmarops-web; do not edit on the server.
 *
 * GTM-111: visit counter, behind ROSMAROPS_VISITS_ON (off). Pages send their path and the referrer's domain with JavaScript (/assets/visits/visits.js); the server adds one to (UTC day, page, language, referrer kind), with closed lists. It stores no IP address, cookie, user agent or identifier, and no time finer than the UTC day in that table (GTM-186: the hourly totals below hold only the hour and the kind). GTM-125: different people per UTC day, from an HMAC of IP and user agent with a key of the day; only today's fingerprints and key exist, both replaced at the day change, and the IP and user agent are never stored. Public read-only totals (visits in rows, people in people) at /wp-json/rosmarops/v1/visits. GTM-220: also the channel of a shared link (via, from ?via= or ?utm_source= in the page address), a closed list in a column of its own, in visits and people.
 *
 * GTM-200 (ordered by Albert 23-11 17:53): people who download. A counted click also adds one to `people` in its own row (day, source, language, os) when the visitor's fingerprint of the day (GTM-125, the same HMAC and key) already has a visit counted today and has no click counted today. The download fingerprints live in their own table, one column, only today's, emptied at the same day change and with the same key as the visit fingerprints. Prefetch and prerender clicks are not counted at all. Nothing else is stored: no IP, user agent or referrer. Public in the `people` field of each row at /wp-json/rosmarops/v1/downloads (0 for the days before).
 *
 * GTM-240 (signed by Albert with block 246): a download click counts only when the request says it is a navigation
 * (Sec-Fetch-Mode: navigate); the redirect is the same either way. What is not counted for being a robot, coming from
 * another origin, an automated browser (visits.js, navigator.webdriver) or a click that is not a navigation, adds one to a
 * total per UTC day, kind (visit or download) and reason, in a table of its own with nothing about the person. Public
 * in the `discarded` field of /wp-json/rosmarops/v1/visits and /downloads: one object per day with a count per reason.
 *
 * GTM-186 (signed by Albert 19-11 12:26): hourly totals. Each visit and each download click that is counted also adds one to (UTC hour, kind), kind visit or download, in a separate table with no other column: no page, language, referrer kind, system or anything about the person. Rows older than 48 hours are deleted in the same write and when the totals are read. Public read-only totals of the last 48 hours at /wp-json/rosmarops/v1/hours, with Cache-Control: max-age=60.
 */

if (!defined('ABSPATH')) {
	exit;
}

const ROSMAROPS_DL_TARGET = 'https://github.com/qtorb/rosmarops/releases/latest';
const ROSMAROPS_DL_ROUTES = ['/download' => 'en', '/es/descargar' => 'es', '/ca/descarregar' => 'ca'];
// Closed list of ?os= values and their direct targets. Absent or unknown: ROSMAROPS_DL_TARGET, stored as ''.
const ROSMAROPS_DL_OS     = [
	'windows'   => 'https://github.com/qtorb/rosmarops/releases/latest/download/rosmarops.exe',
	'mac-arm'   => 'https://github.com/qtorb/rosmarops/releases/latest/download/rosmarops-macos-apple-silicon',
	'mac-intel' => 'https://github.com/qtorb/rosmarops/releases/latest/download/rosmarops-macos-intel',
	'linux-amd64' => 'https://github.com/qtorb/rosmarops/releases/latest/download/rosmarops-linux-amd64',
	'linux-arm64' => 'https://github.com/qtorb/rosmarops/releases/latest/download/rosmarops-linux-arm64',
	// GTM-135: the Microsoft Store listing (signed by Albert 12-11). Same counter, os = store; no new column or data.
	'store'     => 'https://apps.microsoft.com/detail/9P5WDLVWLN8R?mode=direct',
];
const ROSMAROPS_DL_FROM   = [
	'home', 'home-band', 'faq', 'about', 'macos-page', 'linux-page',
	'blog-v040', 'blog-v030', 'blog-launch', 'blog-18of100', 'blog-store', 'blog-map',
	'observatory-map', // GTM-138: the Observatory map (hidden until Albert publishes it)
	'sandbox', // GTM-175: the «Sandbox» section
	'course', // GTM-206: the course lessons («curso»), from the exercise «Now, on your computer»
	// observatory:published-start (generated by observatory/build.py from PUBLISHED_AGENT_PAGES; do not edit by hand)
	'observatory-antigravity',
	'observatory-antigravity-top',
	'observatory-claude-code',
	'observatory-claude-code-top',
	'observatory-cline',
	'observatory-cline-top',
	'observatory-codex',
	'observatory-codex-top',
	'observatory-cursor',
	'observatory-cursor-top',
	'observatory-gemini-cli',
	'observatory-gemini-cli-top',
	'observatory-github-copilot',
	'observatory-github-copilot-top',
	'observatory-grok-bot',
	'observatory-grok-bot-top',
	'observatory-grok-build',
	'observatory-grok-build-top',
	'observatory-hermes-agent',
	'observatory-hermes-agent-top',
	'observatory-kanvas',
	'observatory-kanvas-top',
	// observatory:published-end
];
const ROSMAROPS_DL_DAYS   = 400;

function rosmarops_dl_table() {
	global $wpdb;
	return $wpdb->base_prefix . 'rosmarops_downloads';
}

/** Language of a download route for a request URI, or null if it is not one. */
function rosmarops_dl_route_lang($request_uri) {
	$path = parse_url((string) $request_uri, PHP_URL_PATH);
	if (!is_string($path)) {
		return null;
	}
	$path = rtrim($path, '/');
	return ROSMAROPS_DL_ROUTES[$path] ?? null;
}

/** Source page from ?from=, limited to the closed list; anything else is "other". */
function rosmarops_dl_source($raw) {
	return (is_string($raw) && in_array($raw, ROSMAROPS_DL_FROM, true)) ? $raw : 'other';
}

/** The ?os= key if it is on the closed list, otherwise '' (latest release). */
function rosmarops_dl_os($raw) {
	return (is_string($raw) && isset(ROSMAROPS_DL_OS[$raw])) ? $raw : '';
}

/**
 * GTM-111: a request from someone on the team, signed in to this WordPress: it carries the session cookie WordPress
 * already sets (wordpress_logged_in_<hash>). GTM-126: or a browser of the team marked with ?rosmarops_internal=1,
 * which carries the cookie rosmarops_internal set by consent.js. Only their presence is checked; nothing is read from
 * them, stored or set. Visits and download clicks alike.
 */
function rosmarops_is_team($cookies) {
	foreach (array_keys((array) $cookies) as $name) {
		if (strpos((string) $name, 'wordpress_logged_in_') === 0 || (string) $name === 'rosmarops_internal') {
			return true;
		}
	}
	return false;
}

/**
 * GTM-118: a request that is not a person reading or clicking: no user agent, or one on ROSMAROPS_VISITS_BOTS.
 * The same check for visits and for download clicks. The user agent is looked at, never stored.
 */
function rosmarops_is_bot($server) {
	$ua = (string) ($server['HTTP_USER_AGENT'] ?? '');
	return $ua === '' || preg_match(ROSMAROPS_VISITS_BOTS, $ua) === 1;
}

/** A prefetch or prerender, by Sec-Purpose, Purpose or X-Moz. Visits and download clicks alike; looked at, never kept. */
function rosmarops_is_prefetch($server) {
	$purpose = strtolower(($server['HTTP_SEC_PURPOSE'] ?? '') . ' ' . ($server['HTTP_PURPOSE'] ?? '') . ' ' . ($server['HTTP_X_MOZ'] ?? ''));
	return strpos($purpose, 'prefetch') !== false || strpos($purpose, 'prerender') !== false;
}

/** GTM-240: whether the browser says this request is a navigation (a person following a link). Looked at, never kept. */
function rosmarops_is_navigation($server) {
	return strtolower(trim((string) ($server['HTTP_SEC_FETCH_MODE'] ?? ''))) === 'navigate';
}

/** Redirect target for an os key. */
function rosmarops_dl_target($os) {
	return ROSMAROPS_DL_OS[$os] ?? ROSMAROPS_DL_TARGET;
}

/**
 * Creates the table, or brings a table from before the os column up to date.
 * The migration is one ALTER: existing rows keep their counts with os = '', and stay unique
 * because the old key (day, src, lang) is a prefix of the new one.
 */
function rosmarops_dl_create_table() {
	global $wpdb;
	$t = rosmarops_dl_table();
	$wpdb->query(
		"CREATE TABLE IF NOT EXISTS `$t` (
			day DATE NOT NULL,
			src VARCHAR(40) NOT NULL,
			lang CHAR(2) NOT NULL,
			os VARCHAR(16) NOT NULL DEFAULT '',
			count INT UNSIGNED NOT NULL DEFAULT 0,
			people INT UNSIGNED NOT NULL DEFAULT 0,
			PRIMARY KEY (day, src, lang, os)
		) " . $wpdb->get_charset_collate()
	);
	$cols = $wpdb->get_results("SHOW COLUMNS FROM `$t` LIKE 'os'", ARRAY_A);
	if (is_array($cols) && count($cols) === 0) {
		$wpdb->query("ALTER TABLE `$t` ADD COLUMN os VARCHAR(16) NOT NULL DEFAULT '' AFTER lang, DROP PRIMARY KEY, ADD PRIMARY KEY (day, src, lang, os)");
	}
	// GTM-200: people per row; the rows from before keep their counts with people = 0.
	$cols = $wpdb->get_results("SHOW COLUMNS FROM `$t` LIKE 'people'", ARRAY_A);
	if (is_array($cols) && count($cols) === 0) {
		$wpdb->query("ALTER TABLE `$t` ADD COLUMN people INT UNSIGNED NOT NULL DEFAULT 0 AFTER count");
	}
}

/** Adds one to (UTC day, source, language, os). Only this table is written. */
function rosmarops_dl_count($src, $lang, $os = '', $day = null) {
	global $wpdb;
	$t   = rosmarops_dl_table();
	$day = $day ?? gmdate('Y-m-d');
	$sql = $wpdb->prepare(
		"INSERT INTO `$t` (day, src, lang, os, count) VALUES (%s, %s, %s, %s, 1) ON DUPLICATE KEY UPDATE count = count + 1",
		$day,
		$src,
		$lang,
		$os
	);
	$suppress = $wpdb->suppress_errors(true);
	$ok       = $wpdb->query($sql);
	if ($ok === false) {
		rosmarops_dl_create_table();
		$ok = $wpdb->query($sql);
	}
	$wpdb->suppress_errors($suppress);
	return $ok !== false;
}

/** Aggregate rows of the last ROSMAROPS_DL_DAYS days (UTC), oldest first. */
function rosmarops_dl_rows($today = null) {
	global $wpdb;
	$t     = rosmarops_dl_table();
	$today = $today ?? gmdate('Y-m-d');
	$since = gmdate('Y-m-d', strtotime($today . ' UTC') - (ROSMAROPS_DL_DAYS - 1) * 86400);
	$sql      = $wpdb->prepare("SELECT day, src, lang, os, count, people FROM `$t` WHERE day >= %s ORDER BY day, src, lang, os", $since);
	$suppress = $wpdb->suppress_errors(true);
	$res      = $wpdb->get_results($sql, ARRAY_A);
	if ($res === null || $wpdb->last_error !== '') { // WordPress returns [] on a failed ARRAY_A query
		rosmarops_dl_create_table(); // a table from before the os or the people column
		$res = $wpdb->get_results($sql, ARRAY_A);
	}
	$wpdb->suppress_errors($suppress);
	$rows = [];
	foreach ((array) $res as $r) {
		$rows[] = ['day' => $r['day'], 'from' => $r['src'], 'lang' => $r['lang'], 'os' => $r['os'], 'count' => (int) $r['count'], 'people' => (int) $r['people']];
	}
	return $rows;
}

/**
 * GTM-200: a person who downloads. After a counted click: if this request's fingerprint of the day already has a visit
 * counted today and has no click counted today, it goes into the download fingerprints and the click's row gets one
 * more person. Anything else adds nothing. Only those two tables are written; the IP and user agent are not kept.
 */
function rosmarops_dl_people($server, $src, $lang, $os, $day) {
	$h = rosmarops_people_print($server, rosmarops_people_key($day));
	if ($h === null) {
		return false;
	}
	global $wpdb;
	$v        = rosmarops_people_prints_table();
	$d        = rosmarops_dl_prints_table();
	$t        = rosmarops_dl_table();
	$suppress = $wpdb->suppress_errors(true);
	$ok       = false;
	$seen     = $wpdb->get_results($wpdb->prepare("SELECT h FROM `$v` WHERE h = %s", $h), ARRAY_A);
	if (is_array($seen) && count($seen) === 1) {
		$ins = $wpdb->prepare("INSERT IGNORE INTO `$d` (h) VALUES (%s)", $h);
		$new = $wpdb->query($ins);
		if ($new === false) {
			rosmarops_people_create_tables();
			$new = $wpdb->query($ins);
		}
		if ((int) $new === 1) {
			$ok = $wpdb->query($wpdb->prepare(
				"UPDATE `$t` SET people = people + 1 WHERE day = %s AND src = %s AND lang = %s AND os = %s",
				$day,
				$src,
				$lang,
				$os
			)) !== false;
		}
	}
	$wpdb->suppress_errors($suppress);
	return $ok;
}

/**
 * Counts a click on a download route, unless it comes from the team, a robot or a prefetch (GTM-200), or is not a
 * navigation (GTM-240), and then the
 * person, by rosmarops_dl_people. Returns whether the click was counted. The redirect is the same either way.
 */
function rosmarops_dl_handle($method, $get, $server, $cookies, $lang) {
	if ($method !== 'GET' || rosmarops_is_team($cookies) || rosmarops_is_prefetch($server)) {
		return false;
	}
	// GTM-240: what is not counted for these two reasons is counted apart, as a total per day.
	if (rosmarops_is_bot($server)) {
		rosmarops_discard('download', 'robots');
		return false;
	}
	if (!rosmarops_is_navigation($server)) {
		rosmarops_discard('download', 'not_navigate');
		return false;
	}
	$src = rosmarops_dl_source($get['from'] ?? null);
	$os  = rosmarops_dl_os($get['os'] ?? null);
	$day = rosmarops_visits_today();
	if (!rosmarops_dl_count($src, $lang, $os, $day)) {
		return false;
	}
	rosmarops_hourly_count('download');
	rosmarops_dl_people($server, $src, $lang, $os, $day);
	return true;
}

// Redirect + count, before WordPress resolves the request (no page, no 404).
add_action('muplugins_loaded', function () {
	$method = $_SERVER['REQUEST_METHOD'] ?? 'GET';
	$lang   = rosmarops_dl_route_lang($_SERVER['REQUEST_URI'] ?? '');
	if ($lang === null || ($method !== 'GET' && $method !== 'HEAD')) {
		return;
	}
	$os = rosmarops_dl_os($_GET['os'] ?? null);
	// Robots, prefetches and the team get the same redirect, but are not counted.
	rosmarops_dl_handle($method, $_GET, $_SERVER, $_COOKIE, $lang);
	header('Cache-Control: no-store');
	header('Location: ' . rosmarops_dl_target($os), true, 302);
	exit;
});

// Public, read-only totals. Only GET is registered, so any other method gets no route.
add_action('rest_api_init', function () {
	register_rest_route('rosmarops/v1', '/downloads', [
		'methods'             => 'GET',
		'permission_callback' => '__return_true',
		'callback'            => function () {
			$res = new WP_REST_Response([
				'generated_at' => gmdate('Y-m-d\TH:i:s\Z'),
				'rows'         => rosmarops_dl_rows(),
				'discarded'    => rosmarops_discards_rows('download'),  // GTM-240
			]);
			$res->header('Cache-Control', 'public, max-age=3600');
			return $res;
		},
	]);
	// GTM-186: hourly totals of the last 48 hours, for following the day as it goes. Short cache on purpose; the
	// two routes above keep theirs.
	register_rest_route('rosmarops/v1', '/hours', [
		'methods'             => 'GET',
		'permission_callback' => '__return_true',
		'callback'            => function () {
			$res = new WP_REST_Response(rosmarops_hourly_rows());
			$res->header('Cache-Control', 'max-age=60');
			return $res;
		},
	]);
});


// --------------------------------------------------------------------------------------- what is not counted (GTM-240)

/*
 * GTM-240 (signed by Albert with block 246): what the counters leave out, counted apart. One total per UTC day, kind and
 * reason, and nothing else: no page, IP, fingerprint, user agent or anything about the person. Reasons:
 * - visit: origin (the POST does not come from rosmarops.com), robots (no user agent, or one on the robots list) and
 *   webdriver (an automated browser: visits.js sends this note instead of a visit);
 * - download: robots, and not_navigate (the request is not a navigation: no Sec-Fetch-Mode: navigate).
 * The team and prefetches are left out as before and are not counted here. Kept like the other counts, read for the
 * last ROSMAROPS_DL_DAYS days.
 */
const ROSMAROPS_DISCARD_REASONS = [
	'visit'    => ['origin', 'robots', 'webdriver'],
	'download' => ['robots', 'not_navigate'],
];

function rosmarops_discards_table() {
	global $wpdb;
	return $wpdb->base_prefix . 'rosmarops_discards';
}

function rosmarops_discards_create_table() {
	global $wpdb;
	$t = rosmarops_discards_table();
	$wpdb->query(
		"CREATE TABLE IF NOT EXISTS `$t` (
			day DATE NOT NULL,
			kind VARCHAR(8) NOT NULL,
			reason VARCHAR(16) NOT NULL,
			count INT UNSIGNED NOT NULL DEFAULT 0,
			PRIMARY KEY (day, kind, reason)
		) " . $wpdb->get_charset_collate()
	);
}

/** Adds one to (UTC day, kind, reason). Only reasons of the closed list; nothing else is written. */
function rosmarops_discard($kind, $reason, $day = null) {
	if (!in_array($reason, ROSMAROPS_DISCARD_REASONS[$kind] ?? [], true)) {
		return false;
	}
	global $wpdb;
	$t   = rosmarops_discards_table();
	$sql = $wpdb->prepare(
		"INSERT INTO `$t` (day, kind, reason, count) VALUES (%s, %s, %s, 1) ON DUPLICATE KEY UPDATE count = count + 1",
		$day ?? rosmarops_visits_today(),
		$kind,
		$reason
	);
	$suppress = $wpdb->suppress_errors(true);
	$ok       = $wpdb->query($sql);
	if ($ok === false) {
		rosmarops_discards_create_table();
		$ok = $wpdb->query($sql);
	}
	$wpdb->suppress_errors($suppress);
	return $ok !== false;
}

/**
 * The public totals of one kind: one object per UTC day that has any, oldest first, with every reason of that kind
 * (0 when none): [{"day": "2026-11-29", "robots": 3, "not_navigate": 12}, …]. A read never creates the table.
 */
function rosmarops_discards_rows($kind, $today = null) {
	global $wpdb;
	$t     = rosmarops_discards_table();
	$today = $today ?? gmdate('Y-m-d');
	$since = gmdate('Y-m-d', strtotime($today . ' UTC') - (ROSMAROPS_DL_DAYS - 1) * 86400);
	$suppress = $wpdb->suppress_errors(true);
	$res      = $wpdb->get_results($wpdb->prepare("SELECT day, reason, count FROM `$t` WHERE kind = %s AND day >= %s ORDER BY day, reason", $kind, $since), ARRAY_A);
	$wpdb->suppress_errors($suppress);
	$days = [];
	foreach ((array) $res as $r) {
		if (!isset($days[$r['day']])) {
			$days[$r['day']] = ['day' => $r['day']] + array_fill_keys(ROSMAROPS_DISCARD_REASONS[$kind], 0);
		}
		if (isset($days[$r['day']][$r['reason']])) {
			$days[$r['day']][$r['reason']] = (int) $r['count'];
		}
	}
	return array_values($days);
}

// --------------------------------------------------------------------------------------- hourly totals (GTM-186)

/*
 * GTM-186 (signed by Albert 19-11 12:26, option B of the GTM-185 reading): one total per UTC hour and kind, kind
 * visit or download, so the back office can follow the day as it goes. Only what the counters above already count adds
 * one, after its own count is written, so the same rules for robots, the team and prefetch apply. The table has the
 * hour, the kind and the count, and nothing else. Rows older than 48 hours are deleted in the same write and whenever
 * the totals are read, so no new process runs on the server.
 */
const ROSMAROPS_HOURLY_KINDS = ['visit', 'download'];
const ROSMAROPS_HOURLY_HOURS = 48;

function rosmarops_hourly_table() {
	global $wpdb;
	return $wpdb->base_prefix . 'rosmarops_hourly';
}

function rosmarops_hourly_create_table() {
	global $wpdb;
	$t = rosmarops_hourly_table();
	$wpdb->query(
		"CREATE TABLE IF NOT EXISTS `$t` (
			hour DATETIME NOT NULL,
			kind VARCHAR(8) NOT NULL,
			count INT UNSIGNED NOT NULL DEFAULT 0,
			PRIMARY KEY (hour, kind)
		) " . $wpdb->get_charset_collate()
	);
}

/** Now as a Unix time (a test can fix it with ROSMAROPS_HOURLY_NOW). */
function rosmarops_hourly_now() {
	return defined('ROSMAROPS_HOURLY_NOW') ? (int) ROSMAROPS_HOURLY_NOW : time();
}

/** The start of the current UTC hour, minus $back hours, as 'Y-m-d H:00:00'. */
function rosmarops_hourly_start($back = 0) {
	$h = intdiv(rosmarops_hourly_now(), 3600) - $back;
	return gmdate('Y-m-d H:00:00', $h * 3600);
}

/** Deletes the rows older than the last ROSMAROPS_HOURLY_HOURS hours (the current one included). */
function rosmarops_hourly_prune() {
	global $wpdb;
	$t = rosmarops_hourly_table();
	return $wpdb->query($wpdb->prepare("DELETE FROM `$t` WHERE hour < %s", rosmarops_hourly_start(ROSMAROPS_HOURLY_HOURS - 1)));
}

/** Adds one to the current UTC hour of a kind, and deletes what is older than 48 hours. Only this table is written. */
function rosmarops_hourly_count($kind) {
	if (!in_array($kind, ROSMAROPS_HOURLY_KINDS, true)) {
		return false;
	}
	global $wpdb;
	$t   = rosmarops_hourly_table();
	$sql = $wpdb->prepare(
		"INSERT INTO `$t` (hour, kind, count) VALUES (%s, %s, 1) ON DUPLICATE KEY UPDATE count = count + 1",
		rosmarops_hourly_start(),
		$kind
	);
	$suppress = $wpdb->suppress_errors(true);
	$ok       = $wpdb->query($sql);
	if ($ok === false) {
		rosmarops_hourly_create_table();
		$ok = $wpdb->query($sql);
	}
	rosmarops_hourly_prune();
	$wpdb->suppress_errors($suppress);
	return $ok !== false;
}

/**
 * The last 48 UTC hours, oldest first, the current one last: [{"hour": "2026-11-19T10:00:00Z", "visits": n,
 * "downloads": n}], with 0 for an hour with nothing. Deletes what is older first.
 */
function rosmarops_hourly_rows() {
	global $wpdb;
	$t        = rosmarops_hourly_table();
	$since    = rosmarops_hourly_start(ROSMAROPS_HOURLY_HOURS - 1);
	$suppress = $wpdb->suppress_errors(true);
	rosmarops_hourly_prune();
	$res = $wpdb->get_results($wpdb->prepare("SELECT hour, kind, count FROM `$t` WHERE hour >= %s", $since), ARRAY_A);
	$wpdb->suppress_errors($suppress);
	$got = [];
	foreach ((array) $res as $r) {
		$got[$r['hour']][$r['kind']] = (int) $r['count'];
	}
	$rows = [];
	for ($back = ROSMAROPS_HOURLY_HOURS - 1; $back >= 0; $back--) {
		$h      = rosmarops_hourly_start($back);
		$rows[] = [
			'hour'      => str_replace(' ', 'T', $h) . 'Z',
			'visits'    => $got[$h]['visit'] ?? 0,
			'downloads' => $got[$h]['download'] ?? 0,
		];
	}
	return $rows;
}


// ------------------------------------------------------------------------------------------------- visits (GTM-111)

// On since the privacy policy texts for it were signed (Albert, 07-11, GTM-111 C). Must match ON in site/assets/visits/visits.js.
if (!defined('ROSMAROPS_VISITS_ON')) {
	define('ROSMAROPS_VISITS_ON', true);
}
const ROSMAROPS_VISITS_ORIGIN    = 'https://rosmarops.com';
const ROSMAROPS_VISITS_MAX_BODY  = 512;
const ROSMAROPS_VISITS_BLOGS     = ['/blog/', '/es/blog/', '/ca/blog/'];
// GTM-314: the pages served from site/_static/ (wp/htaccess-static.txt maps each address to its file), which have no
// index.html at their address: address => file in _static/. Until then their visits were counted as "other".
const ROSMAROPS_VISITS_STATIC    = [
	// static:pages-start (generated by observatory/build.py from ABOUT_PAGES; do not edit by hand)
	'/blog/about/' => 'about-en.html',
	'/es/blog/que-es-rosmarops/' => 'about-es.html',
	'/ca/blog/que-es-rosmarops/' => 'about-ca.html',
	// static:pages-end
];
// Referrer domains, closed list: the first matching rule wins (gemini before google). Anything else is "other";
// none is "direct"; rosmarops.com itself is "internal".
const ROSMAROPS_VISITS_REFS      = [
	['gemini', '/^gemini\.google\.com$/'],
	['google', '/(^|\.)google\.[a-z]{2,3}(\.[a-z]{2})?$/'],
	['bing', '/(^|\.)bing\.com$/'],
	['duckduckgo', '/(^|\.)duckduckgo\.com$/'],
	['github', '/(^|\.)github\.com$/'],
	['linkedin', '/(^|\.)(linkedin\.com|lnkd\.in)$/'],
	['x', '/^(x\.com|t\.co|twitter\.com|mobile\.twitter\.com)$/'],
	['hn', '/^news\.ycombinator\.com$/'],
	['reddit', '/(^|\.)reddit\.com$/'],
	['chatgpt', '/^(chatgpt\.com|chat\.openai\.com)$/'],
	['perplexity', '/(^|\.)perplexity\.ai$/'],
	['claude', '/^claude\.ai$/'],
	// GTM-238 §5 (block 235): more AI assistants.
	['deepseek', '/^chat\.deepseek\.com$/'],
	['kimi', '/^(kimi\.com|kimi\.moonshot\.cn)$/'],
	['doubao', '/^doubao\.com$/'],
	['qwen', '/^(chat\.qwen\.ai|tongyi\.aliyun\.com)$/'],
	['copilot', '/^copilot\.microsoft\.com$/'],
	// GEO second reading (signed by Albert 13-12): Grok is one of the assistants of the monthly panel.
	['grok', '/^grok\.com$/'],
];
// GTM-220: the channel a link was shared on, from ?via= (or ?utm_source=) in the address of the page. Closed list,
// decided by Albert on 26-11 (block 201). Any other value is "other"; no parameter is ''. The referrer domain above is
// kept as it was: via is a column of its own.
const ROSMAROPS_VISITS_VIAS      = ['li', 'x', 'yt', 'mail', 'wa', 'hn', 'reddit', 'lobsters', 'awesome', 'qtorb', 'chatgpt', 'perplexity'];
// GTM-238 §5 (block 235): the utm_source these assistants put in their links, kept as the channel's name, not as a domain.
const ROSMAROPS_VISITS_VIA_ALIASES = ['chatgpt.com' => 'chatgpt', 'perplexity.ai' => 'perplexity'];
// User agents that are not a person reading: looked at, never stored.
const ROSMAROPS_VISITS_BOTS      = '/bot|crawl|spider|slurp|headless|lighthouse|preview|python|curl|wget|go-http|java\/|httpclient|okhttp|axios|node-fetch|scrapy|facebookexternalhit|embedly|monitor|uptime|phantom|selenium|playwright|puppeteer/i';

function rosmarops_visits_table() {
	global $wpdb;
	return $wpdb->base_prefix . 'rosmarops_visits';
}

function rosmarops_visits_create_table() {
	global $wpdb;
	$t = rosmarops_visits_table();
	$wpdb->query(
		"CREATE TABLE IF NOT EXISTS `$t` (
			day DATE NOT NULL,
			page VARCHAR(160) NOT NULL,
			lang CHAR(2) NOT NULL,
			ref VARCHAR(16) NOT NULL,
			via VARCHAR(16) NOT NULL DEFAULT '',
			count INT UNSIGNED NOT NULL DEFAULT 0,
			PRIMARY KEY (day, page, lang, ref, via)
		) " . $wpdb->get_charset_collate()
	);
	rosmarops_visits_add_via($t);
}

/**
 * GTM-220: brings a table from before the via column up to date, like the os column of the downloads (one ALTER).
 * Existing rows keep their counts with via = '', and stay unique because the old key is a prefix of the new one.
 */
function rosmarops_visits_add_via($t) {
	global $wpdb;
	$cols = $wpdb->get_results("SHOW COLUMNS FROM `$t` LIKE 'via'", ARRAY_A);
	if (is_array($cols) && count($cols) === 0) {
		$key = $t === rosmarops_people_table() ? 'day, lang, ref, via' : 'day, page, lang, ref, via';
		$wpdb->query("ALTER TABLE `$t` ADD COLUMN via VARCHAR(16) NOT NULL DEFAULT '' AFTER ref, DROP PRIMARY KEY, ADD PRIMARY KEY ($key)");
	}
}

/** Folder that holds the static pages (site/ is deployed next to WordPress). */
function rosmarops_visits_docroot() {
	return defined('ROSMAROPS_VISITS_DOCROOT') ? ROSMAROPS_VISITS_DOCROOT : ABSPATH;
}

/**
 * True if the path is a page of this site: a static page, a blog home, a page served from _static/ (GTM-314), a page
 * of the daily, or a published post or page.
 */
function rosmarops_visits_page_exists($path) {
	$root = rtrim(rosmarops_visits_docroot(), '/');
	if (is_file($root . $path . 'index.html') || in_array($path, ROSMAROPS_VISITS_BLOGS, true)) {
		return true;
	}
	// GTM-314: a page served from _static/ has its file there, not at its address.
	if (isset(ROSMAROPS_VISITS_STATIC[$path]) && is_file($root . '/_static/' . ROSMAROPS_VISITS_STATIC[$path])) {
		return true;
	}
	// The daily synopsis pages (rosmarops-daily.php): its index and one page per date. Only the shape is checked.
	foreach (['/observatory/daily/', '/es/observatorio/diario/', '/ca/observatori/diari/'] as $prefix) {
		if ($path === $prefix || preg_match('#^' . preg_quote($prefix, '#') . '\d{4}-\d{2}-\d{2}/$#', $path)) {
			return true;
		}
	}
	return function_exists('url_to_postid') && url_to_postid(ROSMAROPS_VISITS_ORIGIN . $path) > 0;
}

/**
 * GTM-118: the blog home of its language for the blog's WordPress listings (pagination, categories, tags, author,
 * dates and search), which url_to_postid does not resolve. Only the shape of the path is checked; null if it is none.
 */
function rosmarops_visits_blog_listing($path) {
	$listing = '#^(/es|/ca)?/(blog/(page/\d+|category/[a-z0-9/-]+|tag/[a-z0-9/-]+|author/[a-z0-9-]+(/page/\d+)?|\d{4}(/\d{2}){0,2}(/page/\d+)?|search/[a-z0-9/-]*)|search/[a-z0-9/-]*)/$#';
	if (!preg_match($listing, $path, $m)) {
		return null;
	}
	return ($m[1] ?? '') . '/blog/';
}

/** The page from the path the browser sent: lowercase letters, digits, hyphens and slashes, an existing page; else "other". */
function rosmarops_visits_page($raw) {
	if (!is_string($raw) || strlen($raw) > 150 || !preg_match('#^/[a-z0-9/-]*$#', $raw) || strpos($raw, '//') !== false) {
		return 'other';
	}
	$path = rtrim($raw, '/') . '/';
	if (rosmarops_visits_page_exists($path)) {
		return $path;
	}
	return rosmarops_visits_blog_listing($path) ?? 'other';
}

/** Language from the page path, never from the browser. */
function rosmarops_visits_lang($page) {
	if (strpos($page, '/es/') === 0) {
		return 'es';
	}
	if (strpos($page, '/ca/') === 0) {
		return 'ca';
	}
	return 'en';
}

/** Kind of referrer from the domain the page sent (only the domain is sent). */
function rosmarops_visits_ref($raw) {
	if (!is_string($raw) || $raw === '') {
		return 'direct';
	}
	$host = strtolower($raw);
	if (strlen($host) > 253 || !preg_match('/^[a-z0-9.-]+$/', $host)) {
		return 'other';
	}
	$host = preg_replace('/^www\./', '', $host);
	if ($host === 'rosmarops.com') {
		return 'internal';
	}
	foreach (ROSMAROPS_VISITS_REFS as [$key, $rx]) {
		if (preg_match($rx, $host)) {
			return $key;
		}
	}
	return 'other';
}

/** GTM-220: the channel the browser sent (?via= or ?utm_source=): a value of the closed list, "other", or '' for none. */
function rosmarops_visits_via($raw) {
	if (!is_string($raw) || $raw === '') {
		return '';
	}
	$via = strtolower($raw);
	$via = ROSMAROPS_VISITS_VIA_ALIASES[$via] ?? $via;
	return in_array($via, ROSMAROPS_VISITS_VIAS, true) ? $via : 'other';
}

/** Whether a POST counts: from our own pages, not a prefetch, not a bot, not the team. Headers are looked at, never kept. */
function rosmarops_visits_accept($server, $cookies) {
	return rosmarops_visits_refusal($server, $cookies) === null;
}

/** Why a POST does not count (origin, prefetch, robots, team), or null when it does. Checked in this order. */
function rosmarops_visits_refusal($server, $cookies) {
	if (($server['HTTP_ORIGIN'] ?? '') !== ROSMAROPS_VISITS_ORIGIN) {
		return 'origin';
	}
	if (rosmarops_is_prefetch($server)) {
		return 'prefetch';
	}
	if (rosmarops_is_bot($server)) {
		return 'robots';
	}
	return rosmarops_is_team($cookies) ? 'team' : null;
}

/** Adds one to (UTC day, page, language, referrer kind, channel). Only this table is written. */
function rosmarops_visits_count($page, $lang, $ref, $day = null, $via = '') {
	global $wpdb;
	$t   = rosmarops_visits_table();
	$day = $day ?? gmdate('Y-m-d');
	$sql = $wpdb->prepare(
		"INSERT INTO `$t` (day, page, lang, ref, via, count) VALUES (%s, %s, %s, %s, %s, 1) ON DUPLICATE KEY UPDATE count = count + 1",
		$day,
		$page,
		$lang,
		$ref,
		$via
	);
	$suppress = $wpdb->suppress_errors(true);
	$ok       = $wpdb->query($sql);
	if ($ok === false) {
		rosmarops_visits_create_table();
		$ok = $wpdb->query($sql);
	}
	$wpdb->suppress_errors($suppress);
	return $ok !== false;
}

/**
 * Counts a POST body {"p": path, "r": referrer domain, "v": channel}, if the request is accepted. GTM-240: a refusal for
 * its origin or for being a robot, and the note an automated browser sends instead of a visit ({"d": "webdriver"}),
 * add one to that reason's total of the day; nothing else of the request is kept.
 */
function rosmarops_visits_handle($body, $server, $cookies) {
	if (!is_string($body) || strlen($body) > ROSMAROPS_VISITS_MAX_BODY) {
		return false;
	}
	$refusal = rosmarops_visits_refusal($server, $cookies);
	if ($refusal !== null) {
		if ($refusal === 'origin' || $refusal === 'robots') {
			rosmarops_discard('visit', $refusal);
		}
		return false;
	}
	$in = json_decode($body, true);
	if (is_array($in) && ($in['d'] ?? null) === 'webdriver') {
		rosmarops_discard('visit', 'webdriver');
		return false;
	}
	if (!is_array($in) || !array_key_exists('p', $in)) {
		return false;
	}
	$page = rosmarops_visits_page($in['p'] ?? null);
	// GTM-118: for "other", the language comes from the prefix of the path the browser sent (/es/, /ca/ or none).
	$from = ($page === 'other' && is_string($in['p'] ?? null)) ? rtrim($in['p'], '/') . '/' : $page;
	$lang = rosmarops_visits_lang($from);
	$ref  = rosmarops_visits_ref($in['r'] ?? null);
	$via  = rosmarops_visits_via($in['v'] ?? null);
	$day  = rosmarops_visits_today();
	if (!rosmarops_visits_count($page, $lang, $ref, $day, $via)) {
		return false;
	}
	rosmarops_hourly_count('visit');
	rosmarops_people_count($server, $lang, $ref, $day, $via);
	return true;
}

/** Aggregate rows of the last ROSMAROPS_DL_DAYS days (UTC), oldest first. */
function rosmarops_visits_rows($today = null) {
	global $wpdb;
	$t     = rosmarops_visits_table();
	$today = $today ?? gmdate('Y-m-d');
	$since = gmdate('Y-m-d', strtotime($today . ' UTC') - (ROSMAROPS_DL_DAYS - 1) * 86400);
	$sql      = $wpdb->prepare("SELECT day, page, lang, ref, via, count FROM `$t` WHERE day >= %s ORDER BY day, page, lang, ref, via", $since);
	$suppress = $wpdb->suppress_errors(true);
	$res      = $wpdb->get_results($sql, ARRAY_A);
	if ($wpdb->last_error !== '' && rosmarops_visits_table_exists($t)) {
		rosmarops_visits_create_table(); // GTM-220: a table from before via is brought up to date, then read again
		$res = $wpdb->get_results($sql, ARRAY_A);
	}
	$wpdb->suppress_errors($suppress);
	$rows = [];
	foreach ((array) $res as $r) {
		$rows[] = ['day' => $r['day'], 'page' => $r['page'], 'lang' => $r['lang'], 'ref' => $r['ref'], 'via' => $r['via'], 'count' => (int) $r['count']];
	}
	return $rows;
}

/** Whether a table exists (a read never creates one). */
function rosmarops_visits_table_exists($t) {
	global $wpdb;
	$res = $wpdb->get_results($wpdb->prepare('SHOW TABLES LIKE %s', $t), ARRAY_A);
	return is_array($res) && count($res) > 0;
}

// ------------------------------------------------------------------------------------------ people per day (GTM-125)

/*
 * GTM-125: different people per UTC day, without cookies and without storing IP addresses (the cookieless method of
 * analytics like Plausible, in our own counter; decided by Albert on 09-11). Only for visits that already count, so the
 * same rules for robots, the team and prefetch apply. For each one, the server computes
 * hash_hmac('sha256', REMOTE_ADDR . '|' . user agent, key of the day). REMOTE_ADDR is the visitor's IP on OVH: the
 * one-time check of 09-11 showed it, and that OVH overwrites X-Forwarded-For with the same value; X-Real-IP and
 * Forwarded arrive as the client sends them and are never used. The IP and the user agent are used only to compute the
 * fingerprint and are stored nowhere. The key is 32 random bytes per UTC day, in a network option with its date; on a
 * new day a new key replaces it (the old one no longer exists) and the fingerprints table is emptied. That table holds
 * only today's fingerprints (one column, unique); a fingerprint not yet in it is one more person for (day, language,
 * referrer kind) of that first visit. Those counts are kept with no time limit, like the visits. They stay per day:
 * the hourly totals (GTM-186) count visits and clicks, not people.
 */
const ROSMAROPS_PEOPLE_KEY  = 'rosmarops_people_key';
const ROSMAROPS_PEOPLE_LOCK = 'rosmarops_people_rotating';
const ROSMAROPS_PEOPLE_CRON = 'rosmarops_people_rotate';

/** Today's UTC day (a test can fix it with ROSMAROPS_VISITS_TODAY). */
function rosmarops_visits_today() {
	return defined('ROSMAROPS_VISITS_TODAY') ? ROSMAROPS_VISITS_TODAY : gmdate('Y-m-d');
}

function rosmarops_people_prints_table() {
	global $wpdb;
	return $wpdb->base_prefix . 'rosmarops_visits_prints';
}

/** GTM-200: today's fingerprints that already have a download click counted. One column, like the visit ones. */
function rosmarops_dl_prints_table() {
	global $wpdb;
	return $wpdb->base_prefix . 'rosmarops_download_prints';
}

function rosmarops_people_table() {
	global $wpdb;
	return $wpdb->base_prefix . 'rosmarops_people';
}

function rosmarops_people_create_tables() {
	global $wpdb;
	$p = rosmarops_people_prints_table();
	$t = rosmarops_people_table();
	$wpdb->query("CREATE TABLE IF NOT EXISTS `$p` (h CHAR(64) NOT NULL, PRIMARY KEY (h)) " . $wpdb->get_charset_collate());
	$wpdb->query("CREATE TABLE IF NOT EXISTS `" . rosmarops_dl_prints_table() . "` (h CHAR(64) NOT NULL, PRIMARY KEY (h)) " . $wpdb->get_charset_collate());
	$wpdb->query(
		"CREATE TABLE IF NOT EXISTS `$t` (
			day DATE NOT NULL,
			lang CHAR(2) NOT NULL,
			ref VARCHAR(16) NOT NULL,
			via VARCHAR(16) NOT NULL DEFAULT '',
			count INT UNSIGNED NOT NULL DEFAULT 0,
			PRIMARY KEY (day, lang, ref, via)
		) " . $wpdb->get_charset_collate()
	);
	rosmarops_visits_add_via($t);
}

/**
 * The key of $day (raw bytes), making it on the first request of a new day: the fingerprints table is emptied and the
 * new key replaces the old one, which then no longer exists. Null while another request is making it.
 */
function rosmarops_people_key($day) {
	$cur = get_site_option(ROSMAROPS_PEOPLE_KEY);
	if (is_array($cur) && ($cur['day'] ?? '') === $day && preg_match('/^[0-9a-f]{64}$/', (string) ($cur['key'] ?? '')) === 1) {
		return hex2bin($cur['key']);
	}
	if (!add_site_option(ROSMAROPS_PEOPLE_LOCK, time())) {
		if (time() - (int) get_site_option(ROSMAROPS_PEOPLE_LOCK) < 60) {
			return null;
		}
		update_site_option(ROSMAROPS_PEOPLE_LOCK, time()); // a rotation that died more than a minute ago: take over
	}
	global $wpdb;
	$p        = rosmarops_people_prints_table();
	$suppress = $wpdb->suppress_errors(true);
	if ($wpdb->query("DELETE FROM `$p`") === false) {
		rosmarops_people_create_tables();
	}
	// GTM-200: the download fingerprints go with the visit ones, at the same day change and with the same key.
	if ($wpdb->query("DELETE FROM `" . rosmarops_dl_prints_table() . "`") === false) {
		rosmarops_people_create_tables();
	}
	$wpdb->suppress_errors($suppress);
	$key = bin2hex(random_bytes(32));
	update_site_option(ROSMAROPS_PEOPLE_KEY, ['day' => $day, 'key' => $key]);
	delete_site_option(ROSMAROPS_PEOPLE_LOCK);
	return hex2bin($key);
}

/** The fingerprint of a request for $key: neither the IP nor the user agent can be read back from it. */
function rosmarops_people_print($server, $key) {
	$ip = (string) ($server['REMOTE_ADDR'] ?? '');
	if ($ip === '' || !is_string($key) || strlen($key) !== 32) {
		return null;
	}
	return hash_hmac('sha256', $ip . '|' . (string) ($server['HTTP_USER_AGENT'] ?? ''), $key);
}

/**
 * After a counted visit: one more person for (day, language, referrer kind, channel) if this fingerprint is new today.
 * GTM-220: like the language and the referrer kind, the person keeps the channel of the first visit of the day.
 */
function rosmarops_people_count($server, $lang, $ref, $day, $via = '') {
	$h = rosmarops_people_print($server, rosmarops_people_key($day));
	if ($h === null) {
		return false;
	}
	global $wpdb;
	$p        = rosmarops_people_prints_table();
	$t        = rosmarops_people_table();
	$suppress = $wpdb->suppress_errors(true);
	$ins      = $wpdb->prepare("INSERT IGNORE INTO `$p` (h) VALUES (%s)", $h);
	$new      = $wpdb->query($ins);
	if ($new === false) {
		rosmarops_people_create_tables();
		$new = $wpdb->query($ins);
	}
	$ok = false;
	if ((int) $new === 1) {
		$add = $wpdb->prepare(
			"INSERT INTO `$t` (day, lang, ref, via, count) VALUES (%s, %s, %s, %s, 1) ON DUPLICATE KEY UPDATE count = count + 1",
			$day,
			$lang,
			$ref,
			$via
		);
		$ok = $wpdb->query($add) !== false;
		if (!$ok) {
			rosmarops_people_create_tables(); // GTM-220: a table from before via is brought up to date
			$ok = $wpdb->query($add) !== false;
		}
	}
	$wpdb->suppress_errors($suppress);
	return $ok;
}

/** People per (day, language, referrer kind) of the last ROSMAROPS_DL_DAYS days (UTC), oldest first. */
function rosmarops_people_rows($today = null) {
	global $wpdb;
	$t        = rosmarops_people_table();
	$today    = $today ?? rosmarops_visits_today();
	$since    = gmdate('Y-m-d', strtotime($today . ' UTC') - (ROSMAROPS_DL_DAYS - 1) * 86400);
	$suppress = $wpdb->suppress_errors(true);
	$sql      = $wpdb->prepare("SELECT day, lang, ref, via, count FROM `$t` WHERE day >= %s ORDER BY day, lang, ref, via", $since);
	$res      = $wpdb->get_results($sql, ARRAY_A);
	if ($wpdb->last_error !== '' && rosmarops_visits_table_exists($t)) {
		rosmarops_people_create_tables(); // GTM-220: a table from before via is brought up to date, then read again
		$res = $wpdb->get_results($sql, ARRAY_A);
	}
	$wpdb->suppress_errors($suppress);
	$rows = [];
	foreach ((array) $res as $r) {
		$rows[] = ['day' => $r['day'], 'lang' => $r['lang'], 'ref' => $r['ref'], 'via' => $r['via'], 'count' => (int) $r['count']];
	}
	return $rows;
}

if (ROSMAROPS_VISITS_ON) {
	add_action('rest_api_init', function () {
		register_rest_route('rosmarops/v1', '/visits', [
			'methods'             => 'GET',
			'permission_callback' => '__return_true',
			'callback'            => function () {
				$res = new WP_REST_Response([
					'generated_at' => gmdate('Y-m-d\TH:i:s\Z'),
					'rows'         => rosmarops_visits_rows(),
					'people'       => rosmarops_people_rows(),
					'discarded'    => rosmarops_discards_rows('visit'),  // GTM-240
				]);
				$res->header('Cache-Control', 'public, max-age=3600');
				return $res;
			},
		]);
		register_rest_route('rosmarops/v1', '/visits', [
			'methods'             => 'POST',
			'permission_callback' => '__return_true',
			'callback'            => function () {
				// The same answer whether it counted or not, and nothing set on the browser.
				rosmarops_visits_handle(file_get_contents('php://input', false, null, 0, ROSMAROPS_VISITS_MAX_BODY + 1), $_SERVER, $_COOKIE);
				$res = new WP_REST_Response(null, 204);
				$res->header('Cache-Control', 'no-store');
				return $res;
			},
		]);
	});
	// GTM-125: the key and the fingerprints of the day before go at the start of each UTC day even with no visit.
	add_action(ROSMAROPS_PEOPLE_CRON, function () {
		rosmarops_people_key(rosmarops_visits_today());
	});
	add_action('init', function () {
		if (function_exists('wp_next_scheduled') && !wp_next_scheduled(ROSMAROPS_PEOPLE_CRON)) {
			wp_schedule_event((intdiv(time(), 86400) + 1) * 86400 + 60, 'daily', ROSMAROPS_PEOPLE_CRON); // just after 00:00 UTC
		}
	});
	// WordPress pages (blogs, privacy, about): the same script as the static pages.
	add_action('wp_enqueue_scripts', function () {
		wp_enqueue_script('rosmarops-visits', ROSMAROPS_VISITS_ORIGIN . '/assets/visits/visits.js', [], '5', true);
	});
}
