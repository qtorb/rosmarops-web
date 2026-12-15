<?php
/**
 * Plugin Name: RosmarOps: the home guide, already scheduled, gets its corrected step 2 and two sources (one-time, per site)
 * Description: Once per site (EN /, ES /es/, CA /ca/), corrects «Before you connect an agent to your home» (22-12 11:00 Madrid), which the blog drafts plugin created as a scheduled post on 13-12 and never updates. Signed by Albert on 15-12 (qtorb/rosmarops-vigil docs/briefs/GTM-296.md): step 2 of «How to keep it to what's needed» now says what a user that is not an administrator does and does not limit, and the sources gain two Home Assistant pages (user permissions, exposing entities). The post is found by slug and must be the only one there, scheduled («future») or, if this runs late, published. Both old texts must be there exactly once; otherwise nothing is written and the log says why. Only post_content is written, by ID with $wpdb (no wp_update_post), so the title, excerpt, SEO fields, featured image, date and status stay as they are. The log says whether the post now matches its repository draft (by SHA-256, line endings and trailing newlines aside). Idempotent: a per-site option marks it done, with a lock. The log goes to the option rosmarops_gtm296_log and to wp-content/rosmarops-private/gtm296-<lang>.log, which the deploy reads over SFTP; the deploy then removes this file from the server. Versioned in qtorb/rosmarops-web; do not edit on the server.
 */

if (!defined('ABSPATH')) {
	exit;
}

const ROSMAROPS_GTM296_DONE = 'rosmarops_gtm296_done';
const ROSMAROPS_GTM296_LOCK = 'rosmarops_gtm296_lock';
const ROSMAROPS_GTM296_LOG  = 'rosmarops_gtm296_log';

/** The plan for one site, by its home URL, or null for any other site. «draft» is the SHA-256 of the repository draft. */
function rosmarops_gtm296_plan($home_url) {
	$plans = [
		'https://rosmarops.com' => ['lang' => 'en', 'slug' => 'before-connecting-an-agent-to-your-home',
			'draft' => '9fb222b8d64bf8e84ce304f6b116086c24779d874359b8567e8917fc4f901b50',
			'edits' => [
				['old' => '<li>Sign in with a Home Assistant user that is not an administrator. With <code>/api/mcp/assist</code> you can; with the main address, out of the box, you can\'t.</li>',
					'new' => '<li>Use a Home Assistant user that is not an administrator, with <code>/api/mcp/assist</code>. That limits what the agent does through the MCP server, and nothing else: by Home Assistant\'s design, every user can control every entity, and «Expose» only applies to assistants. With the token in its settings, an agent can open a lock you never exposed through Home Assistant\'s API; we checked it on Home Assistant 2026.12.2. Treat any token you give an agent as a key to the whole house.</li>'],
				['old' => '<li>Home Assistant, 2026.12.2 update: <a href="https://www.home-assistant.io/blog/2026/12/11/critical-security-update-in-home-assistant-2026-12-2/">https://www.home-assistant.io/blog/2026/12/11/critical-security-update-in-home-assistant-2026-12-2/</a></li>
<!-- /wp:list-item --></ul>',
					'new' => '<li>Home Assistant, 2026.12.2 update: <a href="https://www.home-assistant.io/blog/2026/12/11/critical-security-update-in-home-assistant-2026-12-2/">https://www.home-assistant.io/blog/2026/12/11/critical-security-update-in-home-assistant-2026-12-2/</a></li>
<!-- /wp:list-item -->

<!-- wp:list-item -->
<li>Home Assistant, user permissions (developer documentation): <a href="https://contributors.home-assistant.io/core/internals/permissions/">https://contributors.home-assistant.io/core/internals/permissions/</a></li>
<!-- /wp:list-item -->

<!-- wp:list-item -->
<li>Home Assistant, exposing entities to assistants: <a href="https://www.home-assistant.io/voice_control/voice_remote_expose_devices/">https://www.home-assistant.io/voice_control/voice_remote_expose_devices/</a></li>
<!-- /wp:list-item --></ul>'],
			]],
		'https://rosmarops.com/es' => ['lang' => 'es', 'slug' => 'antes-de-conectar-un-agente-a-tu-casa',
			'draft' => 'be4055310556ffbdc2934010786c6504bd349c3a7f5edbf15a2c55cbca642d8d',
			'edits' => [
				['old' => '<li>Inicia sesión con un usuario de Home Assistant que no sea administrador. Con <code>/api/mcp/assist</code> se puede; con la dirección principal, de serie, no.</li>',
					'new' => '<li>Usa un usuario de Home Assistant que no sea administrador, con <code>/api/mcp/assist</code>. Eso limita lo que el agente hace por el servidor MCP, y nada más: por diseño de Home Assistant, cualquier usuario puede controlar todas las entidades, y «Exponer» solo se aplica a los asistentes. Con el token en sus ajustes, un agente puede abrir por la API de Home Assistant un cerrojo que nunca expusiste; lo comprobamos en Home Assistant 2026.12.2. Trata cualquier token que le des a un agente como una llave de toda la casa.</li>'],
				['old' => '<li>Home Assistant, actualización 2026.12.2: <a href="https://www.home-assistant.io/blog/2026/12/11/critical-security-update-in-home-assistant-2026-12-2/">https://www.home-assistant.io/blog/2026/12/11/critical-security-update-in-home-assistant-2026-12-2/</a></li>
<!-- /wp:list-item --></ul>',
					'new' => '<li>Home Assistant, actualización 2026.12.2: <a href="https://www.home-assistant.io/blog/2026/12/11/critical-security-update-in-home-assistant-2026-12-2/">https://www.home-assistant.io/blog/2026/12/11/critical-security-update-in-home-assistant-2026-12-2/</a></li>
<!-- /wp:list-item -->

<!-- wp:list-item -->
<li>Home Assistant, permisos de usuario (documentación para desarrolladores): <a href="https://contributors.home-assistant.io/core/internals/permissions/">https://contributors.home-assistant.io/core/internals/permissions/</a></li>
<!-- /wp:list-item -->

<!-- wp:list-item -->
<li>Home Assistant, exponer entidades a los asistentes: <a href="https://www.home-assistant.io/voice_control/voice_remote_expose_devices/">https://www.home-assistant.io/voice_control/voice_remote_expose_devices/</a></li>
<!-- /wp:list-item --></ul>'],
			]],
		'https://rosmarops.com/ca' => ['lang' => 'ca', 'slug' => 'abans-de-connectar-un-agent-a-casa',
			'draft' => 'd9bcdc6e01bdf3d022f7cc80a0f7c72f442b9de32d1ffa256f987704e017c802',
			'edits' => [
				['old' => '<li>Inicia sessió amb un usuari de Home Assistant que no sigui administrador. Amb <code>/api/mcp/assist</code> es pot; amb l\'adreça principal, de sèrie, no.</li>',
					'new' => '<li>Fes servir un usuari de Home Assistant que no sigui administrador, amb <code>/api/mcp/assist</code>. Això limita el que l\'agent fa pel servidor MCP, i res més: per disseny de Home Assistant, qualsevol usuari pot controlar totes les entitats, i «Exposar» només s\'aplica als assistents. Amb el token als seus ajustos, un agent pot obrir per l\'API de Home Assistant un pany que no has exposat mai; ho vam comprovar a Home Assistant 2026.12.2. Tracta qualsevol token que donis a un agent com una clau de tota la casa.</li>'],
				['old' => '<li>Home Assistant, actualització 2026.12.2: <a href="https://www.home-assistant.io/blog/2026/12/11/critical-security-update-in-home-assistant-2026-12-2/">https://www.home-assistant.io/blog/2026/12/11/critical-security-update-in-home-assistant-2026-12-2/</a></li>
<!-- /wp:list-item --></ul>',
					'new' => '<li>Home Assistant, actualització 2026.12.2: <a href="https://www.home-assistant.io/blog/2026/12/11/critical-security-update-in-home-assistant-2026-12-2/">https://www.home-assistant.io/blog/2026/12/11/critical-security-update-in-home-assistant-2026-12-2/</a></li>
<!-- /wp:list-item -->

<!-- wp:list-item -->
<li>Home Assistant, permisos d\'usuari (documentació per a desenvolupadors): <a href="https://contributors.home-assistant.io/core/internals/permissions/">https://contributors.home-assistant.io/core/internals/permissions/</a></li>
<!-- /wp:list-item -->

<!-- wp:list-item -->
<li>Home Assistant, exposar entitats als assistents: <a href="https://www.home-assistant.io/voice_control/voice_remote_expose_devices/">https://www.home-assistant.io/voice_control/voice_remote_expose_devices/</a></li>
<!-- /wp:list-item --></ul>'],
			]],
	];
	return $plans[rtrim((string) $home_url, '/')] ?? null;
}

/** SHA-256 of a text, with Windows line endings and trailing newlines set aside. */
function rosmarops_gtm296_hash($s) {
	return hash('sha256', rtrim(str_replace("\r\n", "\n", (string) $s), "\n"));
}

/** Makes both edits in the post, or none. Returns a log line. */
function rosmarops_gtm296_post($plan) {
	global $wpdb;
	$slug  = $plan['slug'];
	$found = get_posts(['name' => $slug, 'post_type' => ['post', 'page'], 'post_status' => ['future', 'draft', 'pending', 'publish', 'private', 'trash'], 'numberposts' => 2]);
	if (count($found) !== 1) {
		return 'skipped: ' . ($found ? 'more than one post' : 'no post') . " at {$slug}";
	}
	$p     = $found[0];
	$where = "post {$p->ID} {$slug} ({$p->post_status} for {$p->post_date})";
	if ($p->post_type !== 'post' || !in_array($p->post_status, ['future', 'publish'], true)) {
		return "skipped: {$where} is not a scheduled or published post";
	}
	if (rosmarops_gtm296_hash($p->post_content) === $plan['draft']) {
		return "done: {$where} already matches the repository draft; nothing written";
	}
	$html = $p->post_content;
	foreach ($plan['edits'] as $i => $e) {
		$n = substr_count($html, $e['old']);
		if ($n !== 1) {
			return "skipped: {$where} has old text " . ($i + 1) . " {$n} times; nothing written";
		}
		$html = str_replace($e['old'], $e['new'], $html);
	}
	if ($wpdb->update($wpdb->posts, ['post_content' => $html], ['ID' => $p->ID]) === false) {
		return "failed: {$where} could not be written";
	}
	clean_post_cache($p->ID);
	$hash = rosmarops_gtm296_hash($html);
	return "done: {$where} corrected; " . ($hash === $plan['draft'] ? 'matches the repository draft' : "differs from the repository draft elsewhere (sha256 {$hash})");
}

/** Runs once on this site. Returns the log lines (also stored), or null when there is nothing to run here. */
function rosmarops_gtm296_run() {
	$plan = rosmarops_gtm296_plan(home_url());
	if ($plan === null || get_option(ROSMAROPS_GTM296_DONE)) {
		return null;
	}
	if (!add_option(ROSMAROPS_GTM296_LOCK, time(), '', false)) {
		if (time() - (int) get_option(ROSMAROPS_GTM296_LOCK) < 600) {
			return null; // another request is running it
		}
		update_option(ROSMAROPS_GTM296_LOCK, time(), false); // a run that died more than ten minutes ago: take over
	}
	$log = ['Home guide, step 2 and sources, site ' . $plan['lang'] . ', ' . gmdate('Y-m-d H:i:s') . ' UTC', rosmarops_gtm296_post($plan)];
	update_option(ROSMAROPS_GTM296_LOG, $log, false);
	update_option(ROSMAROPS_GTM296_DONE, gmdate('c'), false);
	delete_option(ROSMAROPS_GTM296_LOCK);
	$dir = WP_CONTENT_DIR . '/rosmarops-private';
	if (!is_dir($dir) && !@mkdir($dir, 0750)) {
		error_log('rosmarops-gtm296-casa: cannot create ' . $dir);
		return $log;
	}
	if (!file_exists($dir . '/.htaccess')) {
		@file_put_contents($dir . '/.htaccess', "Require all denied\n");
	}
	@file_put_contents($dir . '/gtm296-' . $plan['lang'] . '.log', implode("\n", $log) . "\n", FILE_APPEND);
	return $log;
}

add_action('wp_loaded', function () {
	if (wp_doing_ajax() || wp_doing_cron()) {
		return;
	}
	rosmarops_gtm296_run();
});
