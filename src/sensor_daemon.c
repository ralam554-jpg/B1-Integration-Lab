#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <time.h>

int main(int argc, char *argv[]) {
    if (argc < 2) {
        fprintf(stderr, "FATAL: missing output file path\n");
        return 2;
    }
    FILE *fp = fopen(argv[1], "a");
    if (!fp) {
        perror("fopen");
        return 1;
    }
    srand((unsigned int)time(NULL));
    for (int i = 0; i < 200; i++) {
        // Simulated intermittent memory allocation spike (512 KB per loop)
        char *buf = malloc(1024 * 512);
        if (!buf) {
            fprintf(stderr, "ERROR: OOM at iteration %d\n", i);
            fclose(fp);
            return 137;
        }
        memset(buf, 'A', 1024 * 512);

        if (i % 37 == 0) {
            fprintf(fp, ";2026-12-01T16:00:00Z;999.9;45.0;ERR\n");
        } else {
            fprintf(fp, "S-%02d;2026-12-01T16:%02d:%02dZ;%.1f;%.1f;OK\n",
                    (rand() % 12) + 1, (i / 60) % 60, i % 60,
                    18.0 + (rand() % 100) / 10.0, 40.0 + (rand() % 200) / 10.0);
        }
        fflush(fp);
        // Intentional memory leak on every 10th iteration
        if (i % 10 != 0) free(buf);
        usleep(25000);
    }
    fclose(fp);
    return 0;
}
