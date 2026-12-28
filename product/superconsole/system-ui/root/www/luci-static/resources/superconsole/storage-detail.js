'use strict';
'require baseclass';
function note(text) { return E('p', {'class': 'sc-overview-note'}, text); }
function bytes(value) {
 var units = ['B', 'KiB', 'MiB', 'GiB', 'TiB'], n = value, i = 0;
 while (n >= 1024 && i < units.length - 1) { n /= 1024; i++; }
 return n.toLocaleString(undefined, {maximumFractionDigits: i ? 2 : 0}) + ' ' + units[i];
}
return baseclass.extend({render: function(data) {
 if (!data || data.mounts == null) return note(_('Filesystem details unavailable. Retrying automatically.'));
 if (!data.mounts.length) return note(_('No storage filesystems reported.'));
 return E('div', {'class': 'sc-storage-details'}, data.mounts.map(function(volume) {
  var paths = [volume.mount].concat(volume.aliases.filter(function(path) { return path !== volume.mount; }));
  return E('div', {'class': 'sc-resource-volume', 'data-storage-filesystem': volume.id}, [
   E('div', {'class': 'sc-storage-usage'}, [
   E('strong', {}, _(volume.label)),
   volume.readonly ? E('span', {'class': 'sc-overview-pill'}, _('Read-only')) : '',
   volume.temporary ? E('span', {'class': 'sc-overview-pill'}, _('RAM-backed')) : '',
   volume.measured ? E('div', {}, bytes(volume.used) + ' ' + _('used') + ' / ' + bytes(volume.total) + ' ' + _('total')) : note(_('Capacity unavailable.')),
   volume.measured ? E('progress', {'class': 'sc-resource-bar', max: volume.total, value: volume.used, 'aria-label': _(volume.label) + ' ' + _('used')}) : '',
   volume.measured ? note(bytes(volume.available) + ' ' + _('available')) : '',
   ]),
   E('div', {'class': 'sc-storage-metadata'}, [
   note(_('Filesystem') + ': ' + volume.filesystem + ' · ' + _('Device') + ': ' + volume.device),
   note(_('Mounts') + ': ' + paths.join(', ')),
   volume.temporary ? note(_('RAM-backed files share system memory; this is not additional disk capacity.')) : ''
   ])
  ]);
 }));
}});
