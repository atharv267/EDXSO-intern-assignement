-- ============================================================================
-- Seed data: STRICTLY FICTIONAL synthetic records for local testing.
-- Passwords are NEVER stored here. Create Auth users via Supabase Studio /
-- CLI or test harness using env vars.
-- ============================================================================

insert into public.demo_catalog (slug, title, category, summary, is_fictional)
values
  ('fictional-solar-lamp', 'Fictional Solar Study Lamp', 'EdTech Hardware', 'Synthetic demo product ad card for K-12 evening study.', true),
  ('fictional-math-cards', 'Fictional Geometry Flashcards', 'Classroom Kit', 'Synthetic printable card deck demo item.', true),
  ('fictional-lab-timer', 'Fictional Science Lab Timer', 'Lab Tool', 'Synthetic rugged classroom timer demo item.', true),
  ('fictional-notebook-set', 'Fictional Grid Notebook Pack', 'Stationery', 'Synthetic recycled-paper notebook pack demo item.', true),
  ('fictional-globe-mini', 'Fictional Desk Globe', 'Geography', 'Synthetic tactile desk globe demo item.', true),
  ('fictional-reading-light', 'Fictional Clip Reading Light', 'Accessories', 'Synthetic amber-light clip lamp demo item.', true),
  ('fictional-chalk-kit', 'Fictional Dustless Chalk Kit', 'Classroom Kit', 'Synthetic low-dust chalk demo item.', true),
  ('fictional-abacus-wood', 'Fictional Wooden Abacus', 'Primary Math', 'Synthetic counting frame demo item.', true),
  ('fictional-map-bundle', 'Fictional River Map Bundle', 'Geography', 'Synthetic wall map bundle demo item.', true),
  ('fictional-sound-kit', 'Fictional Phonics Card Set', 'Literacy', 'Synthetic early-reading card set demo item.', true),
  ('fictional-ruler-set', 'Fictional Tactile Ruler Set', 'Accessibility', 'Synthetic raised-marking ruler set demo item.', true),
  ('fictional-poster-pack', 'Fictional Lab Safety Posters', 'Lab Tool', 'Synthetic classroom safety poster pack demo item.', true)
on conflict (slug) do nothing;
