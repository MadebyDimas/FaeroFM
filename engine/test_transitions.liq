def is_jingle_track(m) =
  m["type"] == "jingle" or
  m["source"] == "jingles" or
  string.contains(substring="/Jingles/", m["filename"]) or
  string.contains(substring="/jingles/", m["filename"]) or
  string.contains(substring="/Jingles/", m["initial_uri"]) or
  string.contains(substring="/jingles/", m["initial_uri"]) or
  (m["artist"] == "FaeroFM" and (m["title"] == "FaeroFM" or string.contains(substring="Jingle", m["title"]) or string.contains(substring="jingle", m["title"])))
end

def smart_transition(a, b) =
  is_jingle_a = is_jingle_track(a.metadata)
  is_jingle_b = is_jingle_track(b.metadata)

  if is_jingle_a and not is_jingle_b then
    # Jingle -> Music
    add(normalize=false, [
      fade.in(duration=1.2, type="sin", b.source),
      fade.out(duration=0.5, type="sin", a.source)
    ])
  elsif not is_jingle_a and is_jingle_b then
    # Music -> Jingle
    add(normalize=false, [
      fade.out(duration=1.8, type="sin", a.source),
      fade.in(duration=0.3, type="sin", b.source)
    ])
  else
    # Music -> music: logarithmic fades reduce the middle-level dip.
    add(normalize=false, [
      fade.in(duration=3.5, type="log", b.source),
      fade.out(duration=4.0, type="log", a.source)
    ])
  end
end

