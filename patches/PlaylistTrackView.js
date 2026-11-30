.pragma library

// Local presentation only: each position stays independent, even when IDs
// repeat. Never modify the collection array or send a sorting request.
function fold(value) {
    return String(value || "").toLowerCase().trim()
}
function visibleRows(rows, query, mode, ascending) {
    var tokens = fold(query).split(/\s+/).filter(function(t) { return t !== "" })
    if (!tokens.length && mode === "original") return rows.slice()
    var selected = []
    for (var i = 0; i < rows.length; i++) {
        var row = rows[i]
        if (tokens.length) {
            var words = fold(row.title) + " " + fold(row.artist) + " " + fold(row.version)
            if (!tokens.every(function(t) { return words.indexOf(t) >= 0 })) continue
        }
        var key = mode === "added" ? String(row.playlist_added || "")
                : mode === "release" ? String(row.date || "")
                : mode === "artist" ? fold(row.artist) : fold(row.title)
        selected.push({ row: row, key: key, position: i })
    }
    if (mode !== "original") {
        selected.sort(function(a,b) {
            // Unknown dates/names always last. Equal keys keep TIDAL position.
            if (!a.key && b.key) return 1
            if (a.key && !b.key) return -1
            var cmp = mode === "added" || mode === "release"
                ? (a.key < b.key ? -1 : a.key > b.key ? 1 : 0)
                : a.key.localeCompare(b.key)
            return cmp ? (ascending ? cmp : -cmp) : a.position - b.position
        })
    }
    return selected.map(function(v) { return v.row })
}
function pageFor(rows, id, size) {
    if (!id) return 0
    for (var i = 0; i < rows.length; i++)
        if (String(rows[i].id) === String(id)) return Math.floor(i / size)
    return 0
}
