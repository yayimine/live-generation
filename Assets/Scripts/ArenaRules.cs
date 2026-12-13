using System.Collections.Generic;
using UnityEngine;

namespace CubeCoachGame
{
    internal static class ArenaRules
    {
        internal const int HalfWidth = 9;
        internal const int HalfHeight = 5;
        internal const float PlayerSize = 0.64f;
        internal const float GoalSize = 0.68f;

        internal const float ObstacleSize = 1.4f;

        internal static Point[] RandomGoals(int count)
        {
            var candidates = new List<Point>();
            for (int x = -8; x <= 8; x += 2)
            for (int y = -4; y <= 4; y += 2)
                if (x != 0 || y != 0)
                    candidates.Add(new Point(x, y));

            return Sample(candidates, count);
        }

        internal static void PlaceObstacles(Level level, int count)
        {
            // Centers are 3 units apart, leaving open corridors around every block.
            var candidates = new List<Point>();
            for (int x = -6; x <= 6; x += 3)
            for (int y = -3; y <= 3; y += 3)
            {
                if (x == 0 && y == 0)
                    continue;
                if (System.Array.Exists(level.goals, goal =>
                    Mathf.Abs(goal.x - x) < 1.45f && Mathf.Abs(goal.y - y) < 1.45f))
                    continue;
                candidates.Add(new Point(x, y));
            }
            level.obstacles = Sample(candidates, count);
        }

        private static Point[] Sample(List<Point> candidates, int count)
        {
            var selected = new Point[Mathf.Min(count, candidates.Count)];
            for (int i = 0; i < selected.Length; i++)
            {
                int index = Random.Range(0, candidates.Count);
                selected[i] = candidates[index];
                candidates.RemoveAt(index);
            }
            return selected;
        }

        internal static bool IsValidReview(Review review)
        {
            if (review == null)
                return false;
            if (review.estimatedSeconds > 0)
                return review.estimatedSeconds <= 90 && review.nextLevel != null && IsValidLevel(review.nextLevel);
            if (review.rating < 1 || review.rating > 10)
                return false;

            var level = review.nextLevel;
            if (level == null)
                return string.IsNullOrWhiteSpace(review.feedback);
            return !string.IsNullOrWhiteSpace(review.feedback) && IsValidLevel(level);
        }

        private static bool PatrolPoint(Point point) => point != null &&
            Mathf.Abs(point.x) <= 8.6f && Mathf.Abs(point.y) <= 4.6f;

        internal static bool IsValidLevel(Level level)
        {
            if (string.IsNullOrWhiteSpace(level.title) || string.IsNullOrWhiteSpace(level.description) ||
                !(level.seconds >= 15 && level.seconds <= 90) ||
                level.mazeSeed < 0 || level.goals == null || level.goals.Length < 1 || level.goals.Length > 8)
                return false;

            for (int i = 0; i < level.goals.Length; i++)
            {
                var goal = level.goals[i];
                if (goal == null || !IsFinite(goal.x) || !IsFinite(goal.y) ||
                    Mathf.Abs(goal.x) > HalfWidth - 1 || Mathf.Abs(goal.y) > HalfHeight - 1)
                    return false;

                var position = new Vector2(goal.x, goal.y);
                if (position.magnitude < 1.3f)
                    return false;

                for (int j = 0; j < i; j++)
                {
                    var other = level.goals[j];
                    if (Vector2.Distance(position, new Vector2(other.x, other.y)) < 1.4f)
                        return false;
                }
            }

            var blocks = level.obstacles ?? System.Array.Empty<Point>();
            if (level.design != null)
            {
                var design = level.design;
                if (level.mazeSeed <= 0 || blocks.Length != 0 || design.palette < 0 || design.palette > 2 ||
                    design.walls == null || design.walls.Length > 24 || design.patrols == null || design.patrols.Length > 12)
                    return false;
                foreach (var wall in design.walls)
                    if (wall == null || !(wall.w >= 0.5f && wall.h >= 0.5f && wall.x >= -HalfWidth && wall.y >= -HalfHeight &&
                        wall.x + wall.w <= HalfWidth && wall.y + wall.h <= HalfHeight))
                        return false;
                foreach (var patrol in design.patrols)
                    if (patrol == null || !PatrolPoint(patrol.a) || !PatrolPoint(patrol.b) || !(patrol.speed > 0 && patrol.speed <= 3) ||
                        Mathf.Abs(patrol.a.x - patrol.b.x) + Mathf.Abs(patrol.a.y - patrol.b.y) < 0.5f)
                        return false;
            }
            else if (level.mazeSeed > 0)
            {
                var expected = Maze.Goals(level.mazeSeed);
                if (blocks.Length != 0 || level.goals.Length != expected.Length)
                    return false;
                for (int i = 0; i < expected.Length; i++)
                    if (Mathf.Abs(expected[i].x - level.goals[i].x) > 0.001f ||
                        Mathf.Abs(expected[i].y - level.goals[i].y) > 0.001f)
                        return false;
            }
            if (blocks.Length > 5)
                return false;
            for (int i = 0; i < blocks.Length; i++)
            {
                var block = blocks[i];
                if (block == null || !IsFinite(block.x) || !IsFinite(block.y) ||
                    Mathf.Abs(block.x) > 6 || Mathf.Abs(block.y) > 3 ||
                    (Mathf.Abs(block.x) < 1.45f && Mathf.Abs(block.y) < 1.45f))
                    return false;
                foreach (var goal in level.goals)
                    if (Mathf.Abs(goal.x - block.x) < 1.45f && Mathf.Abs(goal.y - block.y) < 1.45f)
                        return false;
                for (int j = 0; j < i; j++)
                    if (Mathf.Abs(block.x - blocks[j].x) < 3 && Mathf.Abs(block.y - blocks[j].y) < 3)
                        return false;
            }
            return true;
        }

        private static bool IsFinite(float value) => !float.IsNaN(value) && !float.IsInfinity(value);
    }
}
