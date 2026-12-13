using System;
using System.Collections.Generic;
using UnityEngine;
using Object = UnityEngine.Object;

namespace CubeCoachGame
{
    internal sealed class ArenaView : IDisposable
    {
        private readonly Transform root;
        private readonly Texture2D texture;
        private readonly Sprite[] sprites = new Sprite[6];
        private readonly SpriteRenderer player;
        private readonly List<SpriteRenderer> goals = new();
        private readonly List<GameObject> obstacles = new();
        private readonly List<Transform> enemies = new();
        private readonly Camera camera;
        private int shownHits;
        private bool pulseGoals;

        internal ArenaView(Transform parent)
        {
            root = new GameObject("Arena").transform;
            root.SetParent(parent, false);

            camera = Camera.main;
            if (camera == null)
            {
                camera = new GameObject("Camera").AddComponent<Camera>();
                camera.transform.SetParent(root, false);
            }
            camera.orthographic = true;
            camera.orthographicSize = 7.6f;
            camera.transform.position = new Vector3(0, 0, -10);
            camera.backgroundColor = new Color(0.035f, 0.055f, 0.09f);

            const int tile = PixelArt.Tile;
            texture = new Texture2D(PixelArt.Width, tile, TextureFormat.RGBA32, false)
            {
                filterMode = FilterMode.Point,
                wrapMode = TextureWrapMode.Clamp
            };
            for (int i = 0; i < sprites.Length; i++)
                sprites[i] = Sprite.Create(texture, new Rect(i * tile, 0, tile, tile),
                    new Vector2(0.5f, 0.5f), tile, 0, SpriteMeshType.FullRect);

            var floor = Box("Tiled floor", Vector2.zero, 1, 0).GetComponent<SpriteRenderer>();
            floor.drawMode = SpriteDrawMode.Tiled;
            floor.size = new Vector2(ArenaRules.HalfWidth * 2, ArenaRules.HalfHeight * 2);
            player = Box("Player", Vector2.zero, ArenaRules.PlayerSize, 3, 5).GetComponent<SpriteRenderer>();
        }

        internal void ShowLevel(Level level, Color32[] pixels)
        {
            texture.SetPixels32(pixels);
            texture.Apply(false);
            pulseGoals = (level.visualStyle & PixelArt.GoalCue) != 0;
            foreach (var goal in goals)
            {
                goal.gameObject.SetActive(false);
                Object.Destroy(goal.gameObject);
            }
            goals.Clear();
            enemies.Clear();

            foreach (var point in level.goals)
            {
                goals.Add(Box("Yellow goal", new Vector2(point.x, point.y),
                    ArenaRules.GoalSize, 2).GetComponent<SpriteRenderer>());
            }

            foreach (var obstacle in obstacles)
            {
                obstacle.SetActive(false);
                Object.Destroy(obstacle);
            }
            obstacles.Clear();
            if (level.obstacles != null)
            {
                foreach (var point in level.obstacles)
                    obstacles.Add(Box("Obstacle", new Vector2(point.x, point.y),
                        ArenaRules.ObstacleSize, 1));
            }

            if (level.mazeSeed > 0)
            {
                foreach (var wall in Maze.Walls(level))
                {
                    var item = Box("Maze wall", wall.center, 1, 1, 2);
                    var renderer = item.GetComponent<SpriteRenderer>();
                    renderer.drawMode = SpriteDrawMode.Tiled;
                    renderer.size = wall.size;
                    obstacles.Add(item);
                }
                var rng = new System.Random(level.visualSeed);
                for (int i = 0; i < 24; i++)
                {
                    var position = new Vector2(rng.Next(-16, 17) * 0.5f, rng.Next(-8, 9) * 0.5f);
                    obstacles.Add(Box("Moss", position, 0.3f + (float)rng.NextDouble() * 0.3f, 5, 1));
                }
                for (int i = 0; i < Maze.EnemyCount(level); i++)
                {
                    var enemy = Box("Patrol", Maze.Enemy(level, i, 0), Maze.EnemySize, 4, 4);
                    obstacles.Add(enemy);
                    enemies.Add(enemy.transform);
                }
                for (int i = 1; i < goals.Count; i++)
                    goals[i].color = new Color(0.48f, 0.42f, 0.33f);
            }
            player.transform.position = Vector3.zero;
            shownHits = 0;
        }

        internal void Draw(RunSession session)
        {
            camera.orthographicSize = Mathf.Max(7.6f, 9.4f / camera.aspect);
            player.transform.position = session.Position;
            player.color = session.Stunned ? new Color(1, 0.43f, 0.45f) : Color.white;
            for (int i = 0; i < enemies.Count; i++)
                enemies[i].position = session.EnemyPosition(i);
            var hits = session.Replay.hits;
            while (shownHits < hits.Count)
                goals[hits[shownHits++].goal].gameObject.SetActive(false);
            if (session.Replay.level.mazeSeed > 0 && shownHits < goals.Count)
                goals[shownHits].color = Color.white;
            if (pulseGoals)
            {
                float intensity = Mathf.PingPong(session.Elapsed * 1.2f, 0.16f) + 0.84f;
                for (int i = shownHits; i < (session.Replay.level.mazeSeed > 0 ? Mathf.Min(shownHits + 1, goals.Count) : goals.Count); i++)
                    goals[i].color = new Color(intensity, intensity, intensity);
            }
        }

        private GameObject Box(string name, Vector2 position, float size, int sprite, int order = -1)
        {
            var box = new GameObject(name);
            box.transform.SetParent(root, false);
            box.transform.position = position;
            box.transform.localScale = Vector2.one * size;
            var renderer = box.AddComponent<SpriteRenderer>();
            renderer.sprite = sprites[sprite];
            renderer.sortingOrder = order < 0 ? sprite + (sprite > 0 ? 1 : 0) : order;
            return box;
        }

        public void Dispose()
        {
            Object.Destroy(root.gameObject);
            foreach (var sprite in sprites)
                Object.Destroy(sprite);
            Object.Destroy(texture);
        }
    }
}
