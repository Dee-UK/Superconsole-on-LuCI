'use strict';
'require view';
'require form';

return view.extend({
    render: function() {
        const m = new form.Map('superconsole_display', _('Signal Display'),
            _('The two digits show signal strength from 00 to 99. LTE and 5G NSA use the LTE anchor. 5G SA uses the NR serving cell.'));
        const s = m.section(form.NamedSection, 'main', 'display');
        const interval = s.option(form.ListValue, 'interval', _('Signal display refresh'));
        for (const seconds of [2, 5, 15, 30])
            interval.value(String(seconds), _('%d seconds').replace('%d', String(seconds)));
        interval.default = '15';
        interval.rmempty = false;

        const brightness = s.option(form.ListValue, 'brightness', _('Signal display brightness'));
        brightness.value('0', _('Off'));
        for (let level = 1; level <= 8; level++)
            brightness.value(String(level));
        brightness.default = '5';
        brightness.rmempty = false;
        return m.render();
    }
});
