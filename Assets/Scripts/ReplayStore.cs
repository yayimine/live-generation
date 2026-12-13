using System;
using System.IO;
using UnityEngine;

namespace CubeCoachGame
{
    internal static class ReplayStore
    {
        internal static string Save(Run run)
        {
            var directory = Application.platform is RuntimePlatform.OSXPlayer or RuntimePlatform.OSXEditor
                ? Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.UserProfile),
                    "Library", "Application Support", "Cube Coach Studio", "data", "runs")
                : Path.Combine(Application.persistentDataPath, "Runs");
            Directory.CreateDirectory(directory);
            var path = Path.Combine(directory, run.id + ".json");
            var temporary = Path.ChangeExtension(path, ".tmp");
            File.WriteAllText(temporary, JsonUtility.ToJson(run, true));
            File.Move(temporary, path);
            return path;
        }

        internal static void SaveReview(string replayPath, Review review)
        {
            if (File.Exists(replayPath))
                File.WriteAllText(Path.ChangeExtension(replayPath, ".review.json"),
                    JsonUtility.ToJson(review, true));
        }
    }
}
