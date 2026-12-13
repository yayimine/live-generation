using System;
using UnityEngine;

namespace CubeCoachGame
{
    // Owns movement and replay events independently of rendering and input devices.
    internal sealed class RunSession
    {
        private const float ContactRange = (ArenaRules.PlayerSize + ArenaRules.GoalSize) / 2;
        internal const int Up = 1, Left = 2, Down = 4, Right = 8;

        private readonly bool[] collected, approached;
        private readonly Rect[] walls;
        private float stunnedUntil, protectedUntil;
        internal bool Stunned => Elapsed < stunnedUntil;
        internal bool Protected => Elapsed < protectedUntil;
        internal Vector2 EnemyPosition(int index) => Maze.Enemy(Replay.level, index, Elapsed);
        private int lastMask = -1;

        internal Run Replay { get; }
        internal Vector2 Position { get; private set; }
        internal float Elapsed { get; private set; }
        internal bool Finished => Replay.endReason != null;

        internal RunSession(Level level, float speed)
        {
            Replay = new Run { id = Guid.NewGuid().ToString("N"), level = level, playerSpeed = speed };
            collected = new bool[level.goals.Length];
            approached = new bool[collected.Length];
            walls = level.mazeSeed > 0 ? Maze.Walls(level) : Array.Empty<Rect>();
        }

        internal void ReleaseInput()
        {
            if (!Finished)
                RecordInput(0);
        }

        internal void Step(int mask, float deltaTime, bool finishRequested)
        {
            if (Finished)
                return;

            RecordInput(mask);
            float frameTime = Mathf.Min(deltaTime, Replay.level.seconds - Elapsed);
            Elapsed += frameTime;
            // Keep collisions bounded even when a rendering hitch used up more of the clock.
            float step = Mathf.Min(frameTime, 0.05f);

            var direction = new Vector2(
                Axis(mask, Right, Left), Axis(mask, Up, Down)).normalized;
            if (Stunned)
                direction = Vector2.zero;
            var next = Position + direction * Replay.playerSpeed * step;
            const float limitX = ArenaRules.HalfWidth - ArenaRules.PlayerSize / 2;
            const float limitY = ArenaRules.HalfHeight - ArenaRules.PlayerSize / 2;
            next.x = Mathf.Clamp(next.x, -limitX, limitX);
            next.y = Mathf.Clamp(next.y, -limitY, limitY);
            // Resolve the axes separately so the player can slide along blocks.
            bool blockedX = Blocked(next.x, Position.y);
            if (blockedX)
                next.x = Position.x;
            bool blockedY = Blocked(next.x, next.y);
            if (blockedY)
                next.y = Position.y;
            if (direction.sqrMagnitude > 0 && (blockedX || blockedY))
                Replay.blockedSeconds += step;
            Replay.distance += Vector2.Distance(Position, next);
            Position = next;

            if (Replay.level.mazeSeed > 0 && !Protected)
            {
                for (int i = 0; i < Maze.EnemyCount(Replay.level); i++)
                {
                    Vector2 offset = Position - EnemyPosition(i);
                    if (Mathf.Max(Mathf.Abs(offset.x), Mathf.Abs(offset.y)) >= 0.63f)
                        continue;
                    Replay.enemyHits++;
                    Position = Vector2.zero;
                    lastMask = -1;
                    RecordInput(mask);
                    stunnedUntil = Elapsed + 0.35f;
                    protectedUntil = Elapsed + 1.8f;
                    break;
                }
            }
            int nextGoal = Replay.hits.Count;
            for (int i = 0; i < collected.Length; i++)
            {
                if (Replay.level.mazeSeed > 0 && i != nextGoal)
                    continue;
                var goal = Replay.level.goals[i];
                if (collected[i])
                    continue;
                float proximity = Mathf.Max(Mathf.Abs(Position.x - goal.x), Mathf.Abs(Position.y - goal.y));
                if (proximity < 1.05f)
                    approached[i] = true;
                if (proximity >= ContactRange)
                    continue;

                collected[i] = true;
                Replay.hits.Add(new Hit { time = Elapsed, goal = i });
            }

            bool completed = Replay.hits.Count == collected.Length;
            bool timedOut = Elapsed >= Replay.level.seconds;
            if (!completed && !timedOut && !finishRequested)
                return;

            for (int i = 0; i < collected.Length; i++)
                if (approached[i] && !collected[i])
                    Replay.nearMisses++;
            Replay.duration = Elapsed;
            Replay.completed = completed;
            Replay.endReason = completed ? "all_goals" : timedOut ? "timeout" : "enter";
            Replay.finalPosition = new Point(Position.x, Position.y);
        }

        private bool Blocked(float x, float y)
        {
            const float margin = ArenaRules.PlayerSize / 2;
            foreach (var wall in walls)
                if (x > wall.xMin - margin && x < wall.xMax + margin &&
                    y > wall.yMin - margin && y < wall.yMax + margin)
                    return true;
            var obstacles = Replay.level.obstacles;
            if (obstacles == null)
                return false;
            const float clearance = (ArenaRules.PlayerSize + ArenaRules.ObstacleSize) / 2;
            foreach (var obstacle in obstacles)
                if (Mathf.Abs(x - obstacle.x) < clearance && Mathf.Abs(y - obstacle.y) < clearance)
                    return true;
            return false;
        }

        private void RecordInput(int mask)
        {
            if (mask == lastMask)
                return;
            Replay.inputs.Add(new InputEvent
            {
                time = Elapsed,
                mask = mask,
                position = new Point(Position.x, Position.y)
            });
            lastMask = mask;
        }

        private static int Axis(int mask, int positive, int negative) =>
            ((mask & positive) != 0 ? 1 : 0) - ((mask & negative) != 0 ? 1 : 0);
    }
}
