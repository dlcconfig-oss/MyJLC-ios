using UnityEngine;

public class Counter : MonoBehaviour {
    public int score = 0;
    public float elapsed = 0f;

    void Start() { Debug.Log("Counter ready"); }
    void Update() { elapsed += Time.deltaTime; }
    public int Add(int amount) {
        if (amount > 0) {
            score += amount;
        }
        return score;
    }
}
