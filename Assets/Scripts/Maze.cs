using UnityEngine;

namespace CubeCoachGame
{
    internal static class Maze
    {
        internal const int EnemyCount = 4;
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

        internal static Vector2 Enemy(int seed, int index, float time)
        {
            float phase = ((seed >> (12 + index * 4)) & 15) * 0.4f;
            float progress = Mathf.PingPong((time + phase) * (0.88f + index * 0.10f), 6.5f);
            return new Vector2(Patrols[index], progress - 3.25f);
        }
    }
}
