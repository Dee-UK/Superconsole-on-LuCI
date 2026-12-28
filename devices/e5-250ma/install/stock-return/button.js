// Included in the stock index template after its application bundle.
(function () {
	'use strict';
	if (location.origin !== 'https://@LAN@' || window.top !== window) return;
	const button = document.createElement('button');
	button.type = 'button';
	button.textContent = 'Restart into OpenWrt…';
	button.className = 'el-button el-button--primary';
	button.hidden = true;
	button.style.display = 'none';
	const help = document.createElement('a');
	help.href = 'https://@LAN@:8444/cgi-bin/openwrt';
	help.target = '_blank';
	help.rel = 'noopener noreferrer';
	help.textContent = 'OpenWrt return unavailable · Check connection';
	help.style.cssText = 'display:none;margin-left:12px';

	// The same login header as the vendor client, sent only to this unit.
	async function request(body) {
		const session = localStorage.getItem('Authorization');
		if (!session) throw Error('Sign in again.');
		const response = await fetch('https://@LAN@:8444/cgi-bin/openwrt', {
			method: 'POST', credentials: 'omit', cache: 'no-store', redirect: 'error',
			headers: { Authorization: session, 'Content-Type': 'text/plain' }, body
		});
		if (!response.ok) throw Error(await response.text());
		return response.text();
	}
	let revision = 0;
	async function refresh() {
		const check = ++revision;
		button.hidden = true;
		button.style.display = help.style.display = 'none';
		if (!button.isConnected || !localStorage.getItem('Authorization')) return;
		try {
			if (await request('status') === 'ready' && check === revision) {
				button.hidden = false;
				button.style.display = '';
			}
		} catch (err) {
			// Browsers may check the factory certificate separately on this port.
			if (check === revision && err instanceof TypeError) help.style.display = '';
		}
	}
	// The stock client builds Maintenance asynchronously inside Advanced.
	// Never replace the vendor reboot button or its event handler.
	function attach() {
		if (button.isConnected) return;
		const reboot = document.querySelector('#sysMain button#LKS_sysMain_1');
		if (!reboot) return;
		reboot.after(button, help);
		refresh();
	}
	button.onclick = async function () {
		if (button.disabled || button.hidden) return;
		button.disabled = true;
		try {
			const nonce = await request('check');
			if (!/^[0-9a-f]{48}$/.test(nonce)) throw Error('Boot Slots unavailable.');
			if (window.confirm('Restart into OpenWrt now? This disconnects all users and changes the management address.')) {
				const result = await request('confirm=' + nonce);
				if (result !== 'Restarting into OpenWrt') throw Error('Restart could not be verified.');
				button.textContent = 'Restarting into OpenWrt…';
				return;
			}
		} catch (err) {
			window.alert(err.message);
			refresh();
		}
		button.disabled = false;
	};
	new MutationObserver(attach).observe(document.body, { childList: true, subtree: true });
	window.addEventListener('storage', refresh);
	window.addEventListener('focus', refresh);
	window.addEventListener('pageshow', attach);
	attach();
})();
