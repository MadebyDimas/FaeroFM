# Beat-grid transition for analyzed, compatible music. Fail open to original crossfade.
def automix_transition(a, b) =
  bpm_a = float_of_string(default=0., a.metadata["automix_bpm"])
  bpm_b = float_of_string(default=0., b.metadata["automix_bpm"])
  if a.metadata["automix_ok"] == "1" and b.metadata["automix_ok"] == "1" and bpm_a > 0. and bpm_b > 0. then
    ratio = bpm_a / bpm_b
    if ratio >= 0.96 and ratio <= 1.04 then
      # Applying soundtouch only inside cross() can drop audio when switching
      # back to the unprocessed source at the end of the transition.
      log(level=2, "AUTOMIX compatible #{bpm_a} -> #{bpm_b}, no tempo shift")
      overlap = 480. / bpm_a
      incoming = b.source
      add(normalize=false, [
        fade.in(duration=overlap, type="log", incoming),
        fade.out(duration=overlap, type="log", a.source)
      ])
    else
      log(level=2, "AUTOMIX fallback: incompatible tempo")
      smart_transition(a, b)
    end
  else
    log(level=2, "AUTOMIX fallback: unanalysed track or jingle")
    smart_transition(a, b)
  end
end
