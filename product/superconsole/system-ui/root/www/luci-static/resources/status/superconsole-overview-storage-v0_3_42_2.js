'use strict';
'require baseclass';
'require status.superconsole-overview-data-v0_3_42_2 as source';
'require superconsole.system-metrics as metrics';
'require superconsole.storage-detail as storage';
return baseclass.extend({
 title: _('Storage & Mounts'),
 load: function() { return source.read(); },
 render: function(reply) { return storage.render(metrics.system({ok: true, value: reply && reply.resources})); }
});
