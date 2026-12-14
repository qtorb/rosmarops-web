<?php
/**
 * Plugin Name: RosmarOps: two scheduled guides corrected on 14-12 (one-time, per site)
 * Description: Once per site (EN /, ES /es/, CA /ca/), corrects two guides that the blog drafts plugin already created as scheduled posts on 14-12, so that each says what its repository draft says now. (1) «Before you clone third-party subagents, skills and MCP servers» (15-12 11:00 Madrid): «and nothing leaves your computer.» becomes «and nothing leaves your computer without your permission.» (ES «y nada sale de tu ordenador sin tu permiso.», CA «i res no surt del teu ordinador sense el teu permís.»), asked by Albert on 14-12 so that it says the same as the program's promise. (2) «Agents that work on the vendor's computer» (17-12 11:00 Madrid): its sources keep one Google entry, about-custom-agents with the page's title of today, and lose gemini-agent-beta, which now answers 301 to it (qtorb/rosmarops-vigil docs/briefs/GTM-293.md, addendum 3, signed by Albert on 14-12). The blog drafts plugin never updates an existing post, hence this one. Each post is found by slug and must be the only post at that slug, scheduled («future») or, if this runs late, published. The old text must be there exactly once; otherwise the post is left alone and the log says why. Only post_content is written, by ID with $wpdb (no wp_update_post), so the title, excerpt, SEO fields, featured image, date and status stay as they are, and a scheduled post stays scheduled. The log also says whether each post now matches its repository draft (by SHA-256, line endings and trailing newlines aside). Idempotent: a per-site option marks it done, with a lock. The log (ids, slugs, statuses, dates and hashes only) goes to the option rosmarops_guias_1412_log and to wp-content/rosmarops-private/guias-1412-<lang>.log, which the deploy reads over SFTP; the deploy then removes this file from the server. Versioned in qtorb/rosmarops-web; do not edit on the server.
 */

if (!defined('ABSPATH')) {
	exit;
}

const ROSMAROPS_GUIAS1412_DONE = 'rosmarops_guias_1412_done';
const ROSMAROPS_GUIAS1412_LOCK = 'rosmarops_guias_1412_lock';
const ROSMAROPS_GUIAS1412_LOG  = 'rosmarops_guias_1412_log';

/** The plan for one site, by its home URL, or null for any other site. «draft» is the SHA-256 of the repository draft. */
function rosmarops_guias1412_plan($home_url) {
	$plans = [
		'https://rosmarops.com' => ['lang' => 'en', 'items' => [
			['slug' => 'before-cloning-subagents-skills-mcp', 'what' => 'before-cloning guide, «without your permission»',
				'old' => 'and nothing leaves your computer.',
				'new' => 'and nothing leaves your computer without your permission.',
				'draft' => '930c5de8ccdf3c22df485c31228b45a04da65cd76ec5a9eeefd2ba1f44b2a99f'],
			['slug' => 'agents-on-the-vendors-computer-what-to-ask', 'what' => 'vendor-computer guide, one Google source',
				'old' => '<li>Google, About the beta: personal and coworker agent features of Gemini in Workspace: <a href="https://knowledge.workspace.google.com/p/gemini-agent-beta">https://knowledge.workspace.google.com/p/gemini-agent-beta</a></li>
<!-- /wp:list-item -->

<!-- wp:list-item -->
<li>Google, Workspace Admin Help, agents: <a href="https://knowledge.workspace.google.com/admin/ai-and-agents/agent-management/about-custom-agents">https://knowledge.workspace.google.com/admin/ai-and-agents/agent-management/about-custom-agents</a></li>',
				'new' => '<li>Google, About the beta: Personal and coworker agent features of Gemini in Workspace: <a href="https://knowledge.workspace.google.com/admin/ai-and-agents/agent-management/about-custom-agents">https://knowledge.workspace.google.com/admin/ai-and-agents/agent-management/about-custom-agents</a></li>',
				'draft' => '4aaadb2a7ba34783829ad588439ca40a7083ff21e58c8dce70c0aa53a0ed27d6'],
		]],
		'https://rosmarops.com/es' => ['lang' => 'es', 'items' => [
			['slug' => 'antes-de-clonar-subagentes-skills-mcp', 'what' => 'before-cloning guide, «without your permission»',
				'old' => 'y nada sale de tu ordenador.',
				'new' => 'y nada sale de tu ordenador sin tu permiso.',
				'draft' => '4ade3858d70b4026b9e958ded13991c00cb00361bcc316be4a25091ad91a38e9'],
			['slug' => 'agentes-ordenador-del-fabricante-que-preguntar', 'what' => 'vendor-computer guide, one Google source',
				'old' => '<li>Google, About the beta: personal and coworker agent features of Gemini in Workspace: <a href="https://knowledge.workspace.google.com/p/gemini-agent-beta">https://knowledge.workspace.google.com/p/gemini-agent-beta</a></li>
<!-- /wp:list-item -->

<!-- wp:list-item -->
<li>Google, Workspace Admin Help, agents: <a href="https://knowledge.workspace.google.com/admin/ai-and-agents/agent-management/about-custom-agents">https://knowledge.workspace.google.com/admin/ai-and-agents/agent-management/about-custom-agents</a></li>',
				'new' => '<li>Google, About the beta: Personal and coworker agent features of Gemini in Workspace: <a href="https://knowledge.workspace.google.com/admin/ai-and-agents/agent-management/about-custom-agents">https://knowledge.workspace.google.com/admin/ai-and-agents/agent-management/about-custom-agents</a></li>',
				'draft' => '0573275748373a663170348ab8beff80ec292449707c5a11c9204c0005b773ec'],
		]],
		'https://rosmarops.com/ca' => ['lang' => 'ca', 'items' => [
			['slug' => 'abans-de-clonar-subagents-skills-mcp', 'what' => 'before-cloning guide, «without your permission»',
				'old' => 'i res no surt del teu ordinador.',
				'new' => 'i res no surt del teu ordinador sense el teu permís.',
				'draft' => '96b9c76370ef1a165ba952777de649de57f7a15a7847212ec16d97282d063de8'],
			['slug' => 'agents-ordinador-del-fabricant-que-preguntar', 'what' => 'vendor-computer guide, one Google source',
				'old' => '<li>Google, About the beta: personal and coworker agent features of Gemini in Workspace: <a href="https://knowledge.workspace.google.com/p/gemini-agent-beta">https://knowledge.workspace.google.com/p/gemini-agent-beta</a></li>
<!-- /wp:list-item -->

<!-- wp:list-item -->
<li>Google, Workspace Admin Help, agents: <a href="https://knowledge.workspace.google.com/admin/ai-and-agents/agent-management/about-custom-agents">https://knowledge.workspace.google.com/admin/ai-and-agents/agent-management/about-custom-agents</a></li>',
				'new' => '<li>Google, About the beta: Personal and coworker agent features of Gemini in Workspace: <a href="https://knowledge.workspace.google.com/admin/ai-and-agents/agent-management/about-custom-agents">https://knowledge.workspace.google.com/admin/ai-and-agents/agent-management/about-custom-agents</a></li>',
				'draft' => '0fb24224b535ae9ea832208d24ddb58de063a6556c111b28d316075c1ba2e809'],
		]],
	];
	return $plans[rtrim((string) $home_url, '/')] ?? null;
}

/** SHA-256 of a text, with Windows line endings and trailing newlines set aside. */
function rosmarops_guias1412_hash($s) {
	return hash('sha256', rtrim(str_replace("\r\n", "\n", (string) $s), "\n"));
}

/** One post: the old text becomes the new one, only if it is there once. Returns a log line. */
function rosmarops_guias1412_item($it) {
	global $wpdb;
	$slug  = $it['slug'];
	$found = get_posts(['name' => $slug, 'post_type' => ['post', 'page'], 'post_status' => ['future', 'draft', 'pending', 'publish', 'private', 'trash'], 'numberposts' => 2]);
	$p     = count($found) === 1 ? $found[0] : null;
	if (!$found) {
		return "skipped: {$it['what']}, no post at {$slug}";
	}
	if (!$p) {
		return "skipped: {$it['what']}, more than one post at {$slug}";
	}
	$where = "post {$p->ID} {$slug} ({$p->post_status} for {$p->post_date})";
	if ($p->post_type !== 'post' || !in_array($p->post_status, ['future', 'publish'], true)) {
		return "skipped: {$it['what']}, {$where} is not a scheduled or published post";
	}
	if (substr_count($p->post_content, $it['old']) === 0 && substr_count($p->post_content, $it['new']) === 1) {
		return "done: {$it['what']}, {$where} already has it; nothing written";
	}
	$n = substr_count($p->post_content, $it['old']);
	if ($n !== 1) {
		return "skipped: {$it['what']}, {$where} has the old text {$n} times; nothing written";
	}
	$html = str_replace($it['old'], $it['new'], $p->post_content);
	if ($wpdb->update($wpdb->posts, ['post_content' => $html], ['ID' => $p->ID]) === false) {
		return "failed: {$it['what']}, {$where} could not be written";
	}
	clean_post_cache($p->ID);
	$same = rosmarops_guias1412_hash($html) === $it['draft'] ? 'matches the repository draft' : 'differs from the repository draft elsewhere (sha256 ' . rosmarops_guias1412_hash($html) . ')';
	return "done: {$it['what']}, {$where} corrected; {$same}";
}

/** Runs once on this site. Returns the log lines (also stored), or null when there is nothing to run here. */
function rosmarops_guias1412_run() {
	$plan = rosmarops_guias1412_plan(home_url());
	if ($plan === null || get_option(ROSMAROPS_GUIAS1412_DONE)) {
		return null;
	}
	if (!add_option(ROSMAROPS_GUIAS1412_LOCK, time(), '', false)) {
		if (time() - (int) get_option(ROSMAROPS_GUIAS1412_LOCK) < 600) {
			return null; // another request is running it
		}
		update_option(ROSMAROPS_GUIAS1412_LOCK, time(), false); // a run that died more than ten minutes ago: take over
	}
	$log = ['Two scheduled guides corrected on 14-12, site ' . $plan['lang'] . ', ' . gmdate('Y-m-d H:i:s') . ' UTC'];
	foreach ($plan['items'] as $it) {
		$log[] = rosmarops_guias1412_item($it);
	}

	update_option(ROSMAROPS_GUIAS1412_LOG, $log, false);
	update_option(ROSMAROPS_GUIAS1412_DONE, gmdate('c'), false);
	delete_option(ROSMAROPS_GUIAS1412_LOCK);
	$dir = WP_CONTENT_DIR . '/rosmarops-private';
	if (!is_dir($dir) && !@mkdir($dir, 0750)) {
		error_log('rosmarops-guias-14-12: cannot create ' . $dir);
		return $log;
	}
	if (!file_exists($dir . '/.htaccess')) {
		@file_put_contents($dir . '/.htaccess', "Require all denied\n");
	}
	@file_put_contents($dir . '/guias-1412-' . $plan['lang'] . '.log', implode("\n", $log) . "\n", FILE_APPEND);
	return $log;
}

add_action('wp_loaded', function () {
	if (wp_doing_ajax() || wp_doing_cron()) {
		return;
	}
	rosmarops_guias1412_run();
});
