using System;
using UnityEngine;

namespace CubeCoachGame
{
    internal sealed class CoachHud : IDisposable
    {
        private const string Alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789:/.-!?+";
        private static readonly string[] Glyphs =
        {
            "0E111F1111","1E111E111E","0F1010100F","1E1111111E","1F101E101F","1F101E1010",
            "0F1013110F","11111F1111","1F0404041F","070202120C","11121C1211","101010101F",
            "111B151111","1119151311","0E1111110E","1E111E1010","0E1111150B","1E111E1211",
            "0F100E011E","1F04040404","111111110E","1111110A04","1111151B11","110A040A11",
            "110A040404","1F0204081F","0E1115110E","040C04040E","1E010E101F","1E0106011E",
            "12121F0202","1F101E011E","0E101E110E","1F02040808","0E110E110E","0E110F010E",
            "0004000400","0102040810","0000000004","00001F0000","0404040004","0E11020404","00041F0400"
        };
        private static readonly Color32 Ink = new(220, 240, 210, 255);
        private readonly Texture2D[] labels = new Texture2D[4];
        private readonly string[] previous = new string[4];

        internal void Draw(RunSession session, int stage, string status, string saveError)
        {
            if (Event.current.type != EventType.Repaint)
                return;

            int scale = Mathf.Max(1, Mathf.FloorToInt(Mathf.Min(Screen.width / 330f, Screen.height / 210f)));
            var run = session.Replay;
            var level = run.level;
            int remaining = Mathf.CeilToInt(Mathf.Max(0, level.seconds - session.Elapsed));
            string title = level.design?.title ?? (level.mazeSeed > 0 ? "LANTERN MAZE" : "CUBE COACH");
            string help = level.mazeSeed > 0 ? "WASD MOVE / ENTER FINISH / FOLLOW THE LIT BEACON" :
                "WASD MOVE / ENTER FINISH / COLLECT THE GOALS";
            string notice = saveError ?? (session.Stunned ? "HIT! BACK TO SPAWN" : status) ?? "";
            Print(0, title, 12, 10, scale * 2);
            Print(1, $"LEVEL {stage:00}  GOALS {run.hits.Count}/{level.goals.Length}  {remaining / 60}:{remaining % 60:00}  HITS {run.enemyHits}",
                12, 28 + scale * 6, scale);
            Print(2, help, 12, Screen.height - 10 - scale * 6, scale);
            Print(3, notice, 12, Screen.height - 14 - scale * 12, scale);
        }

        private void Print(int slot, string value, int x, int y, int scale)
        {
            int length = Mathf.Min(value.Length, (Screen.width - x - 8) / (6 * scale));
            if (length < 1)
                return;
            string text = value.Substring(0, length).ToUpperInvariant();
            if (text != previous[slot])
            {
                if (labels[slot] != null)
                    UnityEngine.Object.Destroy(labels[slot]);
                var texture = new Texture2D(length * 6, 5, TextureFormat.RGBA32, false) { filterMode = FilterMode.Point };
                var pixels = new Color32[length * 6 * 5];
                for (int i = 0; i < length; i++)
                {
                    int glyph = Alphabet.IndexOf(text[i]);
                    if (glyph < 0)
                        continue;
                    for (int row = 0; row < 5; row++)
                    {
                        int bits = Convert.ToInt32(Glyphs[glyph].Substring(row * 2, 2), 16);
                        for (int col = 0; col < 5; col++)
                            if ((bits & (16 >> col)) != 0)
                                pixels[(4 - row) * length * 6 + i * 6 + col] = Ink;
                    }
                }
                texture.SetPixels32(pixels);
                texture.Apply(false, true);
                labels[slot] = texture;
                previous[slot] = text;
            }
            GUI.DrawTexture(new Rect(x, y, labels[slot].width * scale, 5 * scale), labels[slot]);
        }

        public void Dispose()
        {
            foreach (var label in labels)
                if (label != null)
                    UnityEngine.Object.Destroy(label);
        }
    }
}
