using System;
using System.IO;
using UnityEngine;

namespace CubeCoachGame
{
    [Serializable]
    internal sealed class GameConfig
    {
        public int version;
        public string layout;
        public float playerSpeed;
        public int goalCount, obstacleCount;
        public Level level;
        public MapDesign[] designs;
        private int nextDesign;
        internal bool InklingMaps => layout == "inkling";

        [Serializable]
        private sealed class CompactLayout
        {
            public int v, m;
            public float[] g, b;
            public MapDesign design;
            public float p = 4.5f, s = 40f;
        }

        internal static GameConfig Load()
        {
            var args = Environment.GetCommandLineArgs();
            int flag = Array.IndexOf(args, "--game-config");
            if (flag >= 0 && flag + 1 == args.Length)
                throw new ArgumentException("--game-config requires a JSON file path.");
            string path = flag >= 0 ? args[flag + 1] :
                Path.Combine(Application.streamingAssetsPath, "game-config.json");
            return Parse(File.ReadAllText(path));
        }

        internal static GameConfig Parse(string json)
        {
            var config = JsonUtility.FromJson<GameConfig>(json);
            if (config != null && config.version == 0)
            {
                var compact = new CompactLayout();
                JsonUtility.FromJsonOverwrite(json, compact);
                if (compact.v != 1)
                    throw new InvalidDataException("Expected compact level version 1.");
                config = new GameConfig
                {
                    version = 1,
                    layout = "fixed",
                    playerSpeed = compact.p,
                    level = new Level
                    {
                        title = compact.design?.title ?? "Compact arena",
                        description = "Collect all the yellow goals.",
                        seconds = compact.s, mazeSeed = compact.m,
                        goals = compact.design?.goals ?? (compact.m > 0 ? Maze.Goals(compact.m) : Unpack(compact.g)),
                        design = compact.design,
                        obstacles = Unpack(compact.b)
                    }
                };
            }
            if (config == null || config.version != 1 || config.level == null ||
                string.IsNullOrWhiteSpace(config.level.title) || string.IsNullOrWhiteSpace(config.level.description) ||
                !(config.playerSpeed >= 1 && config.playerSpeed <= 8) ||
                !(config.level.seconds >= 15 && config.level.seconds <= 90))
                throw new InvalidDataException("Expected version 1, a level title and description, 15–90 seconds, and playerSpeed 1–8.");

            if (config.obstacleCount < 0 || config.obstacleCount > 5)
                throw new InvalidDataException("obstacleCount must be between 0 and 5.");
            if (config.layout == "random")
            {
                if (config.goalCount < 1 || config.goalCount > 8)
                    throw new InvalidDataException("Random layouts require 1–8 goals.");
            }
            else if (config.layout != "maze" && !config.InklingMaps &&
                (config.layout != "fixed" || !ArenaRules.IsValidLevel(config.level)))
                throw new InvalidDataException("Fixed layout has invalid goals or obstacles.");
            if (config.designs != null)
                foreach (var design in config.designs)
                    if (!ArenaRules.IsValidLevel(new Level { title = design?.title, description = config.level.description,
                        seconds = config.level.seconds, goals = design?.goals, mazeSeed = 1, design = design }))
                        throw new InvalidDataException("Invalid authored map geometry.");

            return config;
        }

        private static Point[] Unpack(float[] points)
        {
            if (points == null)
                return Array.Empty<Point>();
            if (points.Length % 2 != 0)
                throw new InvalidDataException("Compact coordinates must contain flat x,y pairs.");
            var result = new Point[points.Length / 2];
            for (int i = 0; i < result.Length; i++)
                result[i] = new Point(points[i * 2], points[i * 2 + 1]);
            return result;
        }

        internal Level Practice()
        {
            if (layout == "fixed")
                return level;
            if (layout == "maze" || InklingMaps)
            {
                int seed = UnityEngine.Random.Range(1, int.MaxValue);
                MapDesign design = designs is { Length: > 0 } ? designs[nextDesign++ % designs.Length] : null;
                if (InklingMaps)
                    design = Maze.ProceduralDesign(seed);
                return new Level
                {
                    title = design?.title ?? level.title, description = level.description, seconds = level.seconds,
                    mazeSeed = seed, goals = design?.goals ?? Maze.Goals(seed), obstacles = Array.Empty<Point>(), design = design,
                    playerSpeed = playerSpeed
                };
            }
            var generated = new Level
            {
                title = level.title,
                description = level.description,
                seconds = level.seconds,
                goals = ArenaRules.RandomGoals(goalCount)
            };
            ArenaRules.PlaceObstacles(generated, obstacleCount);
            return generated;
        }
    }
}
