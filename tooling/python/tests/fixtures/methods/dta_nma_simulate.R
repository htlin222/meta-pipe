set.seed(7); tests <- c("A","B","C"); se <- c(0.85,0.75,0.65); sp <- c(0.70,0.85,0.90)
rows <- list()
for (i in 1:24) {
  k <- if (i <= 12) sample(3, sample(2:3,1)) else sample(3,1)
  nd <- sample(40:200,1); nn <- sample(100:500,1); u1 <- rnorm(1,0,0.4); u2 <- rnorm(1,0,0.4)
  for (j in k) { ps <- plogis(qlogis(se[j])+u1+rnorm(1,0,0.2)); pp <- plogis(qlogis(sp[j])+u2+rnorm(1,0,0.2))
    TP <- rbinom(1,nd,ps); TN <- rbinom(1,nn,pp)
    rows[[length(rows)+1]] <- data.frame(study=sprintf("S%02d",i), test=tests[j], TP=TP, FN=nd-TP, TN=TN, FP=nn-TN) }
}
write.csv(do.call(rbind,rows), "sim.csv", row.names=FALSE)
