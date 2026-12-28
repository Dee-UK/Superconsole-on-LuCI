'use strict';
'require baseclass';
'require superconsole.system-metrics as metrics';

// Resource summary of the validated native capacity pools. Detailed backing
// filesystems are presented separately on Device & Firmware.
// Runtime aliases and firmware/factory mounts are not extra usable storage pools.
function note(text) { return E('p', {'class': 'sc-overview-note'}, text); }
function capacity(value) {
 return value >= 1073741824 ? (value / 1073741824).toFixed(2) + ' GiB' : metrics.bytes(value);
}
return baseclass.extend({render: function(data) {
 if (!data) return note(_('Storage readings unavailable. Retrying automatically.'));
 var rows = data.storage || [], notes = data.storageNotes || [];
 var content = ['overlay', 'data', 'tmp'].map(function(id) {
  var volume = rows.find(function(v) { return v.id === id; });
  if (!volume) return null;
  var used = 100 * volume.used_bytes / volume.total_bytes;
  return E('div', {'class': 'sc-resource-volume', 'data-storage-role': id}, [
   E('strong', {}, volume.label),
   volume.temporary ? E('span', {'class': 'sc-overview-pill'}, _('RAM')) : '',
   E('div', {}, [E('strong', {'class': 'sc-resource-number'}, capacity(volume.available_bytes)), ' ' + _('available')]),
   E('progress', {'class': 'sc-resource-bar', max: 100, value: used, 'aria-label': volume.label + ' ' + _('used')}),
   note(capacity(volume.used_bytes) + ' ' + _('used') + ' (' + used.toFixed(1) + '%) · ' + capacity(volume.total_bytes) + ' ' + _('total'))
  ]);
 }).filter(function(row) { return row != null; });
 if (!content.length) content.push(note(_('Storage readings unavailable. Retrying automatically.')));
 if (notes.includes('data_volume_absent')) content.push(note(_('No separate data volume mounted.')));
 else if (notes.includes('data_volume_ram')) content.push(note(_('Data files use temporary RAM storage.')));
 else if (notes.includes('data_volume_readonly')) content.push(note(_('The data volume is read-only.')));
 content.push(note(_('Available space excludes filesystem reserves. Temporary files share system RAM.')));
 return E('div', {'class': 'sc-storage-summary'}, content);
}});
