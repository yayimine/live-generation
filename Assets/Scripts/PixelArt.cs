using System;
using UnityEngine;

namespace CubeCoachGame
{
    internal static class PixelArt
    {
        internal const int Tile = 32, Width = 192, GoalCue = 1, WallCue = 2;
        private static readonly uint[][] Palettes =
        {
            new uint[] { 0x182735u, 0x203444u, 0x30495au, 0x46576bu, 0x8598a6u },
            new uint[] { 0x242236u, 0x302942u, 0x47375au, 0x584962u, 0x9b829cu },
            new uint[] { 0x172d2bu, 0x213a32u, 0x315143u, 0x4d6359u, 0x91a291u }
        };

        // The worker only writes managed pixels. Unity uploads the selected atlas on its main thread.
        internal static Color32[][] Prepare(int seed)
        {
            var variants = new Color32[4][];
            for (int style = 0; style < variants.Length; style++)
                variants[style] = Draw(seed, style);
            return variants;
        }

        internal static Color32[] Draw(int seed, int style)
        {
            var palette = Palettes[(seed & int.MaxValue) % Palettes.Length];
            var pixels = new Color32[Width * Tile];
            for (int y = 0; y < Tile; y++)
            for (int x = 0; x < Tile; x++)
            {
                int i = y * Width + x;
                bool speckle = (unchecked(x * 73 + y * 139 + (x ^ y) * 19 + seed) & 63) < 4;
                pixels[i] = ColorOf(x == 0 || y == 0 ? palette[2] : speckle ? palette[1] : palette[0]);
                if ((x == 0 || x == 31) && (y == 0 || y == 31))
                    continue;
                bool edge = x <= 1 || x >= 30 || y <= 1 || y >= 30;
                bool mortar = y == 10 || y == 21 || x == (y / 11 % 2 == 0 ? 11 : 21);
                pixels[i + Tile] = ColorOf(edge ? ((style & WallCue) != 0 ? 0xdce5e4u : palette[4])
                    : y >= 26 ? palette[4] : y <= 5 || mortar ? palette[2] : palette[3]);
                uint goalEdge = (style & GoalCue) != 0 ? 0xfff2abu : 0x9f631cu;
                pixels[i + Tile * 2] = ColorOf(edge ? goalEdge
                    : y > 24 || x < 6 ? 0xffe586u : y < 6 || x > 25 ? 0xd68b28u : 0xffc647u);
                bool eye = y >= 16 && y <= 19 && (x >= 8 && x <= 11 || x >= 20 && x <= 23);
                pixels[i + Tile * 3] = ColorOf(edge || eye ? 0x133742u
                    : y > 24 || x < 6 ? 0xa0ffeeu : y < 6 || x > 25 ? 0x278d99u : 0x54dfceu);
                bool wing = x >= 3 && x <= 28 && y >= 7 && y <= 24 && (y <= 17 || x is >= 9 and <= 22);
                if (wing)
                    pixels[i + Tile * 4] = ColorOf(eye ? 0xffe9c2u
                        : y >= 18 ? 0xff7464u : y >= 10 ? 0xbf3b59u : 0x681c3cu);
                bool tuft = y >= 4 && y <= 24 && (x is >= 13 and <= 18 ||
                    y <= 16 && (x is >= 6 and <= 10 || x is >= 21 and <= 25));
                if (tuft)
                    pixels[i + Tile * 5] = ColorOf(y < 10 ? 0x386251u : y < 18 ? 0x56865du : 0x8bb774u);
            }
            return pixels;
        }

        internal static bool ApplyGenerated(Color32[] atlas, GeneratedArt art)
        {
            if (art == null || art.seed <= 0)
                return false;
            byte[] patrol = new byte[Tile * Tile * 4], moss = new byte[Tile * Tile * 4];
            if (!Convert.TryFromBase64String(art.patrol ?? "", patrol, out int patrolSize) ||
                !Convert.TryFromBase64String(art.moss ?? "", moss, out int mossSize) ||
                patrolSize != patrol.Length || mossSize != moss.Length)
                return false;
            CopySprite(patrol, 4);
            CopySprite(moss, 5);
            return true;

            void CopySprite(byte[] sprite, int slot)
            {
                // The coach encodes rows top-first. Unity textures store the bottom row first.
                for (int y = 0; y < Tile; y++)
                for (int x = 0; x < Tile; x++)
                {
                    int start = ((Tile - 1 - y) * Tile + x) * 4;
                    atlas[y * Width + slot * Tile + x] =
                        new Color32(sprite[start], sprite[start + 1], sprite[start + 2], sprite[start + 3]);
                }
            }
        }

        private static Color32 ColorOf(uint rgb) =>
            new((byte)(rgb >> 16), (byte)(rgb >> 8), (byte)rgb, 255);
    }
}
