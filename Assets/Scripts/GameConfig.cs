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
            else if (config.layout != "fixed" || !ArenaRules.IsValidLevel(config.level))
                throw new InvalidDataException("Fixed layout has invalid goals or obstacles.");

            return config;
        }

        internal Level Practice()
        {
            if (layout == "fixed")
                return level;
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
