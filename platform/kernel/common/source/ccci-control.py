"""Balance shared CCB control opens against port_dev_close in the MediaTek BSP."""

PORT = 'drivers/misc/mediatek/eccci/port/port_proxy.c'


def prepare(tree, source, overlay):
    path = source['safe_file'](tree, PORT)
    data = path.read_bytes()
    expected = overlay['files'][PORT]['reference']['sha256']
    if source['digest'](data) != expected:
        raise ValueError('unreviewed CCCI port source')

    # Shared control accepts concurrent files. All other ports must still
    # atomically acquire the exclusive slot or leave the count untouched.
    old = b'\tif (port->rx_ch != CCCI_CCB_CTRL && atomic_cmpxchg(&port->usage_cnt, 0, 1) != 0) {'
    new = (b'\tif (port->rx_ch == CCCI_CCB_CTRL) {\n'
           b'\t\tatomic_inc(&port->usage_cnt);\n'
           b'\t} else if (atomic_cmpxchg(&port->usage_cnt, 0, 1) != 0) {')
    if data.count(old) != 1:
        raise ValueError('unexpected CCCI shared port open')
    result = data.replace(old, new)
    path.write_bytes(result)
    return {PORT: source['digest'](result)}
