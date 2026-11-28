import type { Skill } from '../../shared/api/client';

/** Joins a new skill into a list that is kept sorted by name, once. */
export function withSkill(skills: Skill[], skill: Skill): Skill[] {
  if (skills.some((s) => s.id === skill.id)) return skills;
  return [...skills, skill].sort((a, b) => a.name.localeCompare(b.name));
}
