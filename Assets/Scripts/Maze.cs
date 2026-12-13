using UnityEngine;

namespace CubeCoachGame
{
    internal static class Maze
    {
        internal const float EnemySize = 0.74f;
        private static readonly float[] Columns = { -5.25f, -1.9f, 1.9f, 5.25f };
        private static readonly float[] Patrols = { -7.35f, -3.55f, 3.55f, 7.35f };

        internal static Point[] Goals(int seed)
        {
            int h = (seed & 1) == 0 ? 1 : -1;
            int v = (seed & 2) == 0 ? 1 : -1;
            float d = 3.55f + ((seed >> 10) & 3) * 0.125f;
            return new Point[] { new(-7.4f * h, -d * v), new(-3.55f * h, d * v),
                new(0, -d * v), new(3.55f * h, d * v), new(7.4f * h, d * v), new(7.4f * h, -d * v) };
        }

        internal static Rect[] Walls(int seed)
        {
            int h = (seed & 1) == 0 ? 1 : -1;
            int v = (seed & 2) == 0 ? 1 : -1;
            var walls = new Rect[Columns.Length];
            for (int i = 0; i < walls.Length; i++)
            {
                float edge = 1.9f + ((seed >> (2 + i * 2)) & 3) * 0.25f;
                bool gapAtTop = (i % 2 == 0 ? v : -v) > 0;
                walls[i] = new Rect(Columns[i] * h - 0.4f, gapAtTop ? -5 : -edge, 0.8f, 5 + edge);
            }
            return walls;
        }

        internal static Rect[] Walls(Level level) => level.design == null ? Walls(level.mazeSeed) :
            System.Array.ConvertAll(level.design.walls, wall => new Rect(wall.x, wall.y, wall.w, wall.h));

        internal static int EnemyCount(Level level) => level.design?.patrols.Length ?? Patrols.Length;

        internal static MapDesign ProceduralDesign(int seed)
        {
            var rng = new System.Random(seed);
            var cells = new System.Collections.Generic.List<int>();
            for (int i = 0; i < 21; i++)
                if (i != 10)
                    cells.Add(i);
            for (int i = cells.Count - 1; i > 0; i--)
            {
                int other = rng.Next(i + 1);
                (cells[i], cells[other]) = (cells[other], cells[i]);
            }
            int next = 0;
            Point Take()
            {
                int cell = cells[next++];
                return new Point((cell % 7 - 3) * 2.45f, (1 - cell / 7) * 3.1f);
            }

            var goals = new Point[rng.Next(4, 7)];
            var walls = new MapWall[rng.Next(3, 8)];
            var patrols = new PatrolPath[rng.Next(2, 6)];
            for (int i = 0; i < goals.Length; i++)
                goals[i] = Take();
            for (int i = 0; i < walls.Length; i++)
            {
                var cell = Take();
                bool vertical = rng.Next(2) == 0;
                float width = vertical ? .7f : 1.6f, height = vertical ? 1.6f : .7f;
                walls[i] = new MapWall { x = cell.x - width / 2, y = cell.y - height / 2, w = width, h = height };
            }
            for (int i = 0; i < patrols.Length; i++)
            {
                var cell = Take();
                bool vertical = rng.Next(2) == 0;
                float dx = vertical ? 0 : .95f, dy = vertical ? .95f : 0;
                patrols[i] = new PatrolPath { a = new Point(cell.x - dx, cell.y - dy),
                    b = new Point(cell.x + dx, cell.y + dy), speed = 1.2f };
            }
            return new MapDesign { title = $"Lantern Maze {seed % 1000:000}", source = "Procedural", palette = rng.Next(3),
                goals = goals, walls = walls, patrols = patrols };
        }

        internal static Vector2 Enemy(Level level, int index, float time)
        {
            if (level.design == null)
                return Enemy(level.mazeSeed, index, time);
            var path = level.design.patrols[index];
            var start = new Vector2(path.a.x, path.a.y);
            var end = new Vector2(path.b.x, path.b.y);
            return Vector2.Lerp(start, end, Mathf.PingPong(time * path.speed / Vector2.Distance(start, end), 1));
        }

        internal static Vector2 Enemy(int seed, int index, float time)
        {
            float phase = ((seed >> (12 + index * 4)) & 15) * 0.4f;
            float progress = Mathf.PingPong((time + phase) * (0.88f + index * 0.10f), 6.5f);
            return new Vector2(Patrols[index], progress - 3.25f);
        }
    }
}
